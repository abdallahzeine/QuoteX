"""Connection and workspace input validation and secret storage."""
from django.db import transaction
from rest_framework import serializers
from agent.conf import agent_conf
from agent.llm import registry
from agent.models import AgentSettings, LLMConnection
from agent.security import crypto
from agent.security.url_policy import check_connection_url, UrlPolicyError
from agent.security.configuration import unsafe, shield
from .common import StrictSerializer
from .provider_metadata import read_metadata


# Bound JSON numeric options to a portable signed 32-bit range before downstream use.
MAX_OPTION_NUMBER = 2**31 - 1


def supported_number(value):
    # Comparing integers directly avoids OverflowError from conversion to float.
    # The same bounds reject NaN and infinities without calling math.isfinite().
    return type(value) in (int, float) and -MAX_OPTION_NUMBER <= value <= MAX_OPTION_NUMBER


def validate_ordinary(value):
    if unsafe(value):
        raise serializers.ValidationError('Credentials must use encrypted api_key, search_key, headers or env fields; remove them from ordinary configuration.')
    return value


def validate_url(value):
    validate_ordinary(value)
    try:
        return check_connection_url(value)
    except UrlPolicyError as error:
        raise serializers.ValidationError(str(error)) from error


def positive_options(value, allowed):
    if not isinstance(value, dict) or set(value)-set(allowed):
        raise serializers.ValidationError('Expected an object with supported options.')
    for key, number in value.items():
        if not supported_number(number) or number<=0:
            raise serializers.ValidationError(f'{key} must be positive and no greater than {MAX_OPTION_NUMBER}.')
        if key in ('max_steps','max_concurrent_runs','max_tool_result_chars','max_output_tokens','context_window') and not isinstance(number,int):
            raise serializers.ValidationError(f'{key} must be an integer.')
    return value


class SecretSerializer(StrictSerializer):
    secrets = {}  # input -> (encrypted column, hint column, JSON?)

    def save(self, **kwargs):
        for name, (encrypted, hint, is_json) in self.secrets.items():
            if name in self.validated_data:
                value = self.validated_data.pop(name)
                kwargs[encrypted] = crypto.encrypt_json(value) if is_json else crypto.encrypt(value)
                kwargs[hint] = {k:crypto.secret_hint(v) for k,v in value.items()} if is_json else crypto.secret_hint(value)
        return super().save(**kwargs)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for name, (encrypted, hint, _) in self.secrets.items():
            data['has_'+name] = bool(getattr(instance, encrypted))
            data[name+'_hint'] = getattr(instance, hint)
        return data


class ConnectionSerializer(SecretSerializer):
    is_default = serializers.BooleanField(required=False)
    api_key = serializers.CharField(write_only=True, required=False, allow_blank=True, trim_whitespace=False)
    secrets = {'api_key': ('encrypted_api_key','api_key_hint',False)}

    class Meta:
        model = LLMConnection
        fields = ['id','name','provider','base_url','default_model','params','enabled','is_default','models_cache',
                  'last_check_ok','last_check_message','last_check_model','last_check_supports_tools','last_checked_at','api_key']
        read_only_fields = ['id','models_cache','last_check_ok','last_check_message','last_check_model',
                            'last_check_supports_tools','last_checked_at']
        validators = []  # default uniqueness is coordinated transactionally in save

    def validate_base_url(self, value):
        return validate_url(value)

    def validate_params(self, value):
        if not isinstance(value,dict) or set(value)-{'max_output_tokens','context_window','temperature','extra'}:
            raise serializers.ValidationError('Invalid provider parameters.')
        positive_options({k:v for k,v in value.items() if k in ('max_output_tokens','context_window')}, ['max_output_tokens','context_window'])
        if 'temperature' in value and not supported_number(value['temperature']):
            raise serializers.ValidationError(f'temperature must be a number between {-MAX_OPTION_NUMBER} and {MAX_OPTION_NUMBER}.')
        if not isinstance(value.get('extra',{}),dict):
            raise serializers.ValidationError('extra must be an object.')
        return validate_ordinary(value)

    def validate(self, attrs):
        if not attrs.get('base_url', getattr(self.instance,'base_url','')):
            # The base URL defaults to the kind's first preset (OpenRouter for OpenAI-compatible).
            kind = attrs.get('provider', getattr(self.instance,'provider',registry.OpenAICompatibleProvider.kind))
            attrs['base_url'] = next((p.base_url for p in registry.PRESETS if p.kind == kind), registry.DEFAULT_BASE_URL)
        enabled = attrs.get('enabled', getattr(self.instance,'enabled',True))
        if not enabled:
            attrs['is_default'] = False
        return attrs

    def save(self, **kwargs):
        with transaction.atomic():
            if self.validated_data.get('is_default'):
                LLMConnection.objects.filter(is_default=True).update(is_default=False)
            return super().save(**kwargs)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.update(read_metadata(instance))
        data['base_url'] = shield(data['base_url'])
        data['params'] = shield(data['params'])
        return data


class SettingsSerializer(SecretSerializer):
    search_key = serializers.CharField(write_only=True, required=False, allow_blank=True, trim_whitespace=False)
    secrets = {'search_key': ('encrypted_search_key','search_key_hint',False)}

    class Meta:
        model = AgentSettings
        fields = ['default_permission_mode','custom_instructions','search_backend','search_key','search_base_url',
                  'memory_write_mode','disabled_builtin_skills','limits']

    def validate_limits(self, value):
        return positive_options(value, agent_conf.LIMITS)

    def validate_disabled_builtin_skills(self, value):
        if not isinstance(value,list) or any(not isinstance(v,str) for v in value):
            raise serializers.ValidationError('Expected a list of names.')
        return value

    def validate_search_base_url(self, value):
        return validate_url(value) if value else ''

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['search_base_url'] = shield(data['search_base_url'])
        return data
