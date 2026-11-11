"""Owner and workspace memory management, independent of runtime memory selection."""
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from agent.models import MemoryItem
from .common import AgentView, page
from .serializers_facilities import MemorySerializer


def visible(user):
    return MemoryItem.objects.filter(Q(scope='workspace') | Q(scope='user',owner=user))


def authorize(user, scope):
    if scope=='workspace' and not user.is_staff:
        raise PermissionDenied('Only staff can manage workspace memory.')


class Memory(AgentView):
    def get(self, request):
        rows=visible(request.user)
        for key in ['scope','kind','source']:
            if key in request.query_params:
                rows=rows.filter(**{key:request.query_params[key]})
        search=request.query_params.get('search','')
        rows=rows.filter(Q(title__icontains=search)|Q(content__icontains=search))
        return Response(page(rows,request,lambda row:MemorySerializer(row).data))

    def post(self, request):
        serializer=MemorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        scope=serializer.validated_data.get('scope','user')
        authorize(request.user,scope)
        serializer.save(owner=request.user if scope=='user' else None,source='user')
        return Response(serializer.data,status=201)

    def delete(self, request):
        if request.query_params.get('scope')!='user':
            raise ValidationError({'scope':['Specify scope=user to delete your own items.']})
        MemoryItem.objects.filter(scope='user',owner=request.user).delete()
        return Response(status=204)


class MemoryDetail(AgentView):
    def patch(self, request, pk):
        row=get_object_or_404(visible(request.user),pk=pk)
        authorize(request.user,row.scope)
        serializer=MemorySerializer(row,data=request.data,partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        row=get_object_or_404(visible(request.user),pk=pk)
        authorize(request.user,row.scope)
        row.delete()
        return Response(status=204)
