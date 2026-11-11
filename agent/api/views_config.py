"""Workspace configuration and tool policy endpoints."""
from dataclasses import asdict
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from agent.models import AgentSettings, LLMConnection, ToolPolicy
from agent.llm import registry
from agent.llm.base import ProviderError
from agent.tools.registry import describe_catalogue
from agent.security.crypto import DecryptionError
from agent.security.url_policy import UrlPolicyError
from .common import AgentView, IsStaffOrReadOnly
from .serializers_config import ConnectionSerializer, SettingsSerializer
from . import connection_actions


class Providers(AgentView):
    def get(self, request):
        return Response({'kinds':list(registry.provider_kinds()), 'presets':[asdict(p) for p in registry.PRESETS],
                         'fields':['name','provider','base_url','api_key','default_model','params'],
                         'can_manage': bool(request.user.is_staff)})


class Connections(AgentView):
    permission_classes = [IsAuthenticated, IsStaffOrReadOnly]

    def get(self, request):
        return Response(ConnectionSerializer(LLMConnection.objects.all(),many=True).data)

    def post(self, request):
        serializer = ConnectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(created_by=request.user)
        return Response(serializer.data,status=201)


class ConnectionDetail(Connections):
    def get(self, request, pk):
        return Response(ConnectionSerializer(get_object_or_404(LLMConnection,pk=pk)).data)

    def patch(self, request, pk):
        serializer=ConnectionSerializer(get_object_or_404(LLMConnection,pk=pk),data=request.data,partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        get_object_or_404(LLMConnection,pk=pk).delete()
        return Response(status=204)

    post = None


class ConnectionAction(AgentView):
    permission_classes = [IsAuthenticated, IsStaffOrReadOnly]
    action = None

    def post(self, request, pk):
        connection=get_object_or_404(LLMConnection,pk=pk)
        try:
            result = getattr(connection_actions,self.action)(connection)
        except (ProviderError, DecryptionError, UrlPolicyError) as error:
            return Response({'detail':connection_actions.safe_text(error,connection)}, status=502)
        return Response(result)


class Settings(AgentView):
    permission_classes = [IsAuthenticated, IsStaffOrReadOnly]

    def get(self, request):
        return Response(SettingsSerializer(AgentSettings.load()).data)

    def patch(self, request):
        serializer=SettingsSerializer(AgentSettings.load(),data=request.data,partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class Tools(AgentView):
    def get(self, request):
        return Response([{'name':e.tool.name,'description':e.tool.description,'input_schema':e.tool.input_schema,
                          'source':e.tool.source,'risk':e.tool.risk,'policy':e.policy,'available':e.available,'reason':e.reason}
                         for e in describe_catalogue()])


class PolicyInput(serializers.Serializer):
    tool_name=serializers.CharField(max_length=64)
    rule=serializers.ChoiceField(choices=['allow','ask','deny'])


class ToolPolicies(AgentView):
    permission_classes = [IsAuthenticated, IsStaffOrReadOnly]

    def put(self, request):
        serializer=PolicyInput(data=request.data,many=True)
        serializer.is_valid(raise_exception=True)
        known={e.tool.name for e in describe_catalogue()}
        if any(d['tool_name'] not in known for d in serializer.validated_data):
            raise serializers.ValidationError({'tool_name':['Unknown tool.']})
        with transaction.atomic():
            for d in serializer.validated_data:
                ToolPolicy.objects.update_or_create(tool_name=d['tool_name'],defaults={'rule':d['rule']})
        return Response(serializer.validated_data)
