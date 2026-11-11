"""Shared HTTP boundaries; all endpoints explicitly use session authentication."""
from django.db import IntegrityError
from django.core.paginator import Paginator
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView
from agent.runtime.runs import RunControlError


class IsStaffOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or request.user.is_staff


class IsOwner(BasePermission):
    def has_object_permission(self, request, view, obj):
        owner = getattr(obj, 'owner_id', None)
        if owner is None and hasattr(obj, 'conversation'):
            owner = obj.conversation.owner_id
        return owner == request.user.pk


class AgentView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        from agent.runtime.executor import ensure_recovered
        ensure_recovered()

    def handle_exception(self, exc):
        from rest_framework.response import Response
        if isinstance(exc, RunControlError):
            return Response({'detail': exc.message}, status=exc.status_code)
        if isinstance(exc, IntegrityError):
            return Response({'detail': 'Conflicting record; reload and try again.'}, status=409)
        if isinstance(exc, NotImplementedError):
            return Response({'detail': 'This facility is not implemented yet.'}, status=501)
        return super().handle_exception(exc)


class StrictSerializer(serializers.ModelSerializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise ValidationError({'detail': 'Request body must be a JSON object.'})
        writable = {name for name, field in self.fields.items() if not field.read_only}
        unknown = set(data) - writable
        if unknown:
            raise ValidationError({key: ['Unknown or read-only field.'] for key in unknown})
        return super().to_internal_value(data)


def integer(query, name, default=0, maximum=None):
    try:
        value = int(query.get(name, default))
        if value < 0 or (maximum is not None and value > maximum):
            raise ValueError
        return value
    except (TypeError, ValueError):
        raise ValidationError({name: ['Expected a non-negative integer.']})


def boolean(query, name):
    value = query.get(name)
    if value not in ('true', 'false'):
        raise ValidationError({name: ['Expected true or false.']})
    return value == 'true'


def page(queryset, request, serialize):
    paginator = Paginator(queryset, 50)
    result = paginator.get_page(integer(request.query_params, 'page', 1))
    return {'count': paginator.count, 'page': result.number, 'num_pages': paginator.num_pages,
            'page_size': 50, 'has_next': result.has_next(), 'has_previous': result.has_previous(),
            'results': [serialize(row) for row in result]}
