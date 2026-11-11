"""Management inputs for later runtime facilities; no runtime integration here."""
import re
from urllib.parse import urlsplit
from rest_framework import serializers
from agent.mcp.adapter import canonical_slug
from agent.mcp.transports import has_shell_syntax
from agent.models import McpServer, MemoryItem, Skill, SkillFile
from agent.security.redact import contains_secret
from .common import StrictSerializer
from .serializers_config import SecretSerializer, validate_ordinary
from agent.security.configuration import shield


class McpSerializer(SecretSerializer):
    env = serializers.DictField(child=serializers.CharField(allow_blank=True, trim_whitespace=False), write_only=True, required=False)
    headers = serializers.DictField(child=serializers.CharField(allow_blank=True, trim_whitespace=False), write_only=True, required=False)
    args = serializers.ListField(child=serializers.CharField(), required=False)
    disabled_tools = serializers.ListField(child=serializers.CharField(), required=False)
    timeout_s = serializers.IntegerField(min_value=1, max_value=3600, required=False)
    secrets = {'env':('encrypted_env','env_hints',True),'headers':('encrypted_headers','header_hints',True)}

    class Meta:
        model = McpServer
        fields = ['id','name','slug','transport','command','args','url','approval','disabled_tools','timeout_s',
                  'enabled','status','last_error','tools_cache','tools_fetched_at','env','headers']
        read_only_fields = ['id','status','last_error','tools_cache','tools_fetched_at']

    def validate_env(self, value):
        if any(not name or '=' in name or '\x00' in name for name in value):
            raise serializers.ValidationError('Environment names must be non-empty without = or NUL.')
        return value

    def validate_headers(self, value):
        if any(not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name) for name in value):
            raise serializers.ValidationError('Header names must be HTTP tokens.')
        return value

    def validate_slug(self, value):
        if '__' in value:
            raise serializers.ValidationError('A slug cannot contain a double underscore.')
        others = McpServer.objects.exclude(pk=getattr(self.instance, 'pk', None)).values_list('slug', flat=True)
        if canonical_slug(value) in {canonical_slug(slug) for slug in others}:
            raise serializers.ValidationError('Another server has a slug that gives the same tool names.')
        return value

    def validate(self, attrs):
        for field in ('command', 'args', 'url'):
            if field in attrs:
                try:
                    validate_ordinary(attrs[field])
                except serializers.ValidationError as error:
                    raise serializers.ValidationError({field: error.detail}) from error
        if has_shell_syntax(attrs.get('command','')):
            raise serializers.ValidationError({'command':['Give a program name or path, not a shell line; put arguments in the argument list.']})
        transport=attrs.get('transport',getattr(self.instance,'transport','stdio'))
        if transport=='stdio' and not attrs.get('command',getattr(self.instance,'command','')):
            raise serializers.ValidationError({'command':['A command is required.']})
        if transport=='streamable_http':
            url = attrs.get('url',getattr(self.instance,'url',''))
            try:
                parts = urlsplit(url)
                parts.port
                if parts.scheme not in ('http','https') or not parts.hostname or parts.username is not None or parts.password is not None:
                    raise ValueError
            except ValueError:
                raise serializers.ValidationError({'url':['Expected an HTTP URL without credentials.']})
            attrs['url'] = url
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for field in ('command', 'args', 'url'):
            data[field] = shield(data[field])
        return data


class MemorySerializer(StrictSerializer):
    content=serializers.CharField(max_length=2000,allow_blank=True,required=False)

    class Meta:
        model=MemoryItem
        fields=['id','scope','kind','title','content','pinned','enabled','source','source_conversation',
                'use_count','last_used_at','created_at','updated_at']
        read_only_fields=['id','source','source_conversation','use_count','last_used_at','created_at','updated_at']

    def validate(self, attrs):
        if self.instance and 'scope' in attrs and attrs['scope']!=self.instance.scope:
            raise serializers.ValidationError({'scope':['An item cannot change scope.']})
        text=attrs.get('title',getattr(self.instance,'title',''))+'\n'+attrs.get('content',getattr(self.instance,'content',''))
        if contains_secret(text):
            raise serializers.ValidationError({'content':['Do not store secrets in memory.']})
        return attrs


class SkillFileInput(serializers.Serializer):
    path=serializers.CharField(max_length=255,trim_whitespace=False)
    content=serializers.CharField(allow_blank=True,trim_whitespace=False)

    def validate_path(self,value):
        from agent.skills._paths import reference_path
        try:
            reference_path(value)
        except ValueError as error:
            raise serializers.ValidationError(str(error)) from error
        return value


class SkillSerializer(StrictSerializer):
    files=SkillFileInput(many=True,required=False)
    description=serializers.CharField()  # the cap is agent_conf.SKILLS, checked below
    body=serializers.CharField(allow_blank=True,required=False,trim_whitespace=False)

    class Meta:
        model=Skill
        fields=['id','name','description','body','enabled','files','created_at','updated_at']
        read_only_fields=['id','created_at','updated_at']

    def validate_name(self,value):
        if not re.fullmatch(r'[a-z0-9-]{1,64}',value):
            raise serializers.ValidationError('Use 1 to 64 lowercase letters, digits or hyphens.')
        return value

    def validate_description(self,value):
        return self.capped(value,'max_description_chars','Description')

    def validate_body(self,value):
        from agent.skills.parser import normalize_body
        return self.capped(normalize_body(value),'max_body_chars','Body')

    @staticmethod
    def capped(value,key,label):
        from agent.conf import agent_conf
        limit=agent_conf.SKILLS[key]
        if len(value)>limit:
            raise serializers.ValidationError(f'{label} exceeds {limit} characters.')
        return value

    def validate_files(self,value):
        from agent.conf import agent_conf
        limits=agent_conf.SKILLS
        from agent.skills._paths import path_key
        paths=[path_key(f['path']) for f in value]
        sizes=[len(f['content'].encode('utf-8')) for f in value]
        if len(value)>limits['max_files'] or len(set(paths))!=len(paths) or any(n>limits['max_file_bytes'] for n in sizes) or sum(sizes)>limits['max_total_bytes']:
            raise serializers.ValidationError('Duplicate paths (even by case) or file size/count limit exceeded.')
        if any('\x00' in f['content'] for f in value):
            raise serializers.ValidationError('Files must be text.')
        return value

    def validate(self, attrs):
        from agent.skills.importer import SkillBundle, validate_bundle, SkillImportError
        from agent.skills.parser import ParsedSkill, SkillFormatError
        from agent.skills import registry
        row = self.instance
        values = {key: attrs.get(key, getattr(row, key, default))
                  for key, default in [('name', ''), ('description', ''), ('body', '')]}
        files = attrs.get('files')
        if files is None:
            files = list(row.files.values('path', 'content')) if row else []
        try:
            metadata = registry.stored_metadata(row) if row else {}
            validate_bundle(SkillBundle(ParsedSkill(**values, metadata=metadata),
                                       {f['path']: f['content'] for f in files}))
        except (SkillImportError, SkillFormatError) as error:
            raise serializers.ValidationError({'skill': [str(error)]}) from error
        return attrs

    def create(self, data):
        files=data.pop('files',[])
        row=super().create(data)
        self.store_files(row,files)
        return row

    def update(self, row, data):
        files=data.pop('files',None)
        row=super().update(row,data)
        if files is not None:
            row.files.all().delete()
            self.store_files(row,files)
        return row

    @staticmethod
    def store_files(row, files):
        SkillFile.objects.bulk_create([SkillFile(skill=row,**f) for f in files])
