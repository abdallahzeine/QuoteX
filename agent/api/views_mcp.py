"""Management of MCP configuration. Testing delegates to the MCP hub contract."""
from dataclasses import asdict
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from agent.models import McpServer
from agent.mcp import hub
from agent.security import crypto
from .common import AgentView, IsStaffOrReadOnly
from .serializers_facilities import McpSerializer


CONNECTION_FIELDS = ('transport', 'command', 'args', 'url', 'timeout_s')
CONNECTION_SECRETS = (('env', 'encrypted_env'), ('headers', 'encrypted_headers'))


def connection_changed(row, data):
    """Whether ``data`` changes a setting a connection is made from (the same values again
    change nothing)."""
    if any(field in data and data[field] != getattr(row, field) for field in CONNECTION_FIELDS):
        return True
    return any(name in data and data[name] != crypto.decrypt_json(getattr(row, column))
               for name, column in CONNECTION_SECRETS)


class Servers(AgentView):
    permission_classes=[IsAuthenticated,IsStaffOrReadOnly]

    def get(self,request):
        return Response(McpSerializer(McpServer.objects.all(),many=True).data)

    def post(self,request):
        serializer=McpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data,status=201)


class ServerDetail(Servers):
    def get(self,request,pk):
        return Response(McpSerializer(get_object_or_404(McpServer,pk=pk)).data)

    def patch(self,request,pk):
        row=get_object_or_404(McpServer,pk=pk)
        serializer=McpSerializer(row,data=request.data,partial=True)
        serializer.is_valid(raise_exception=True)
        data=serializer.validated_data
        changed=connection_changed(row,data)
        # The last test result describes the old connection; only a new one invalidates it.
        reset={'status':'unknown','last_error':'','tools_cache':[],'tools_fetched_at':None} if changed else {}
        serializer.save(**reset)
        if changed or data.get('enabled') is False:
            hub.get_hub().close(row)  # a session opened with the old settings must not outlive them
        return Response(serializer.data)

    def delete(self,request,pk):
        row=get_object_or_404(McpServer,pk=pk)
        hub.get_hub().close(row)
        row.delete()
        return Response(status=204)

    post=None


class ServerTest(AgentView):
    permission_classes=[IsAuthenticated,IsStaffOrReadOnly]

    def post(self,request,pk):
        row=get_object_or_404(McpServer,pk=pk)
        return Response(asdict(hub.get_hub().refresh(row)))
