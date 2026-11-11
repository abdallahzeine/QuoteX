"""Management of MCP configuration. Testing delegates to the MCP hub contract."""
from dataclasses import asdict
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from agent.models import McpServer
from agent.mcp import hub
from .common import AgentView, IsStaffOrReadOnly
from .serializers_facilities import McpSerializer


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
        # The lifecycle hook becomes active when the hub is implemented.
        try:
            hub.get_hub().close(row)
        except NotImplementedError:
            pass
        serializer.save(status='unknown',last_error='',tools_cache=[],tools_fetched_at=None)
        return Response(serializer.data)

    def delete(self,request,pk):
        row=get_object_or_404(McpServer,pk=pk)
        try:
            hub.get_hub().close(row)
        except NotImplementedError:
            pass
        row.delete()
        return Response(status=204)

    post=None


class ServerTest(AgentView):
    permission_classes=[IsAuthenticated,IsStaffOrReadOnly]

    def post(self,request,pk):
        row=get_object_or_404(McpServer,pk=pk)
        return Response(asdict(hub.get_hub().refresh(row)))
