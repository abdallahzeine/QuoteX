"""Skill CRUD; import/export and built-ins delegate to their defined contracts."""
from dataclasses import asdict
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from agent.models import AgentSettings, Skill
from agent.skills import registry, importer
from agent.skills.parser import SkillFormatError
from .common import AgentView, IsStaffOrReadOnly
from .serializers_facilities import SkillSerializer


class Skills(AgentView):
    permission_classes=[IsAuthenticated,IsStaffOrReadOnly]

    def get(self,request):
        return Response([asdict(info) for info in registry.list_skills()])

    def post(self,request):
        serializer=SkillSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            serializer.save(created_by=request.user)
        return Response(serializer.data,status=201)


class SkillDetail(Skills):
    http_method_names=['get','patch','delete','head','options']

    def get(self,request,pk):
        return Response(SkillSerializer(get_object_or_404(Skill,pk=pk)).data)

    def patch(self,request,pk):
        serializer=SkillSerializer(get_object_or_404(Skill,pk=pk),data=request.data,partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            serializer.save()
        return Response(serializer.data)

    def delete(self,request,pk):
        get_object_or_404(Skill,pk=pk).delete()
        return Response(status=204)


class SkillImport(AgentView):
    permission_classes=[IsAuthenticated,IsStaffOrReadOnly]

    def post(self,request):
        upload=request.FILES.get('file')
        if upload is None:
            raise serializers.ValidationError({'file':['An upload is required.']})
        from agent.conf import agent_conf
        if upload.size>agent_conf.SKILLS['max_total_bytes']:
            raise serializers.ValidationError({'file':['Upload is too large.']})
        data=upload.read(agent_conf.SKILLS['max_total_bytes'] + 1)
        if len(data)>agent_conf.SKILLS['max_total_bytes']:
            raise serializers.ValidationError({'file':['Upload is too large.']})
        try:
            bundle=importer.read_upload(upload.name,data)
            row=importer.save_bundle(bundle,user=request.user)
        except importer.SkillImportError as error:
            raise serializers.ValidationError({'file':[str(error)]}) from error
        return Response(SkillSerializer(row).data,status=201)


class SkillExport(AgentView):
    def get(self,request,pk):
        row=get_object_or_404(Skill,pk=pk)
        try:
            archive=importer.export_zip(row.name)
        except (importer.SkillImportError,SkillFormatError) as error:
            raise serializers.ValidationError({'skill':[str(error)]}) from error
        response=HttpResponse(archive,content_type='application/zip')
        response['Content-Disposition']=f'attachment; filename="{row.name}.zip"'
        return response


class BuiltinSkill(AgentView):
    permission_classes=[IsAuthenticated,IsStaffOrReadOnly]

    def patch(self,request,name):
        class Input(serializers.Serializer):
            enabled=serializers.BooleanField()
        serializer=Input(data=request.data)
        serializer.is_valid(raise_exception=True)
        if name not in {s.name for s in registry.builtin_skills()}:
            from rest_framework.exceptions import NotFound
            raise NotFound('Unknown built-in skill.')
        with transaction.atomic():
            row=AgentSettings.load()
            row=AgentSettings.objects.select_for_update().get(pk=row.pk)
            disabled=set(row.disabled_builtin_skills)
            if serializer.validated_data['enabled']:
                disabled.discard(name)
            else:
                disabled.add(name)
            row.disabled_builtin_skills=sorted(disabled)
            row.save(update_fields=['disabled_builtin_skills'])
        return Response({'name':name,**serializer.validated_data})
