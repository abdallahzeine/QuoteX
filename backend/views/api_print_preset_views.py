"""Authenticated API for the single editable print template per document type.

There is exactly one template per (user, document_type): the user's
customization of the built-in factory default.  Users can edit a template or
reset it to the factory default; they cannot create, delete, or duplicate
templates (a missing row simply means "use the factory default").
"""

from copy import deepcopy
from typing import Mapping

from django.db import transaction
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import PrintPreset
from ..print_presets.defaults import get_factory_default
from ..print_presets.schema import CONFIG_VERSION, DOCUMENT_TYPES
from ..print_presets.validation import (
    ConfigValidationError,
    _contains_forbidden_markup,
    normalize_config,
    validate_or_raise,
)


class RequestDataError(ValueError):
    """A malformed request body or query parameter."""


class _PrintTemplateAPIView(APIView):
    """Map the feature's domain validation errors to consistent HTTP 400s."""

    def handle_exception(self, exc):
        if isinstance(exc, ConfigValidationError):
            return Response(
                {"detail": "Invalid print template configuration.", "errors": exc.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if isinstance(exc, RequestDataError):
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)


def _request_body(request) -> Mapping:
    body = request.data
    if not isinstance(body, Mapping):
        raise RequestDataError("Request body must be a JSON object.")
    return body


def _document_type(value) -> str:
    if not isinstance(value, str) or value not in DOCUMENT_TYPES:
        raise RequestDataError(
            "document_type must be one of: " + ", ".join(DOCUMENT_TYPES) + "."
        )
    return value


def _query_document_type(request) -> str:
    value = request.query_params.get("document_type")
    if value is None or value == "":
        raise RequestDataError("document_type query parameter is required.")
    return _document_type(value)


def _template_payload(preset):
    return {
        "document_type": preset.document_type,
        "config": deepcopy(preset.config),
        "is_factory": False,
        "config_version": preset.config_version,
        "id": preset.id,
        "created_at": preset.created_at.isoformat() if preset.created_at else None,
        "updated_at": preset.updated_at.isoformat() if preset.updated_at else None,
    }


def _effective_template(user, document_type):
    """Return the user's saved template, or the factory default when unset."""
    preset = PrintPreset.objects.filter(
        owner=user,
        document_type=document_type,
    ).first()
    if preset is None:
        return {
            "document_type": document_type,
            # ``get_factory_default`` returns a deep copy; the response never
            # exposes mutable module state.
            "config": get_factory_default(document_type),
            "is_factory": True,
            "config_version": CONFIG_VERSION,
            "id": None,
            "created_at": None,
            "updated_at": None,
        }
    return _template_payload(preset)


def _validate_config_body(body, document_type):
    config = body.get("config")
    if config is None:
        raise RequestDataError("config is required.")
    config = deepcopy(config)
    validate_or_raise(config, document_type)
    return normalize_config(config)


class PrintTemplateView(_PrintTemplateAPIView):
    """GET: effective template (saved or factory) for one document type.

    PUT: save the user's customization of that template (upsert).
    DELETE: reset the template back to the factory default.
    """

    def get(self, request):
        document_type = _query_document_type(request)
        return Response(_effective_template(request.user, document_type))

    def put(self, request):
        body = _request_body(request)
        document_type = _document_type(body.get("document_type"))
        config = _validate_config_body(body, document_type)
        with transaction.atomic():
            preset, _ = PrintPreset.objects.update_or_create(
                owner=request.user,
                document_type=document_type,
                defaults={
                    "config": deepcopy(config),
                    "config_version": config["version"],
                },
            )
        return Response(_template_payload(preset))

    def delete(self, request):
        document_type = _query_document_type(request)
        PrintPreset.objects.filter(
            owner=request.user,
            document_type=document_type,
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PrintPresetFactoryDefaultView(_PrintTemplateAPIView):
    def get(self, request):
        document_type = _query_document_type(request)
        return Response(get_factory_default(document_type))


urlpatterns = [
    path(
        "api/print-presets/",
        PrintTemplateView.as_view(),
        name="api_print_template",
    ),
    path(
        "api/print-presets/factory-default/",
        PrintPresetFactoryDefaultView.as_view(),
        name="api_print_preset_factory_default",
    ),
]
