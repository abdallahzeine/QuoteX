from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..payloads.print_templates import print_template_payload
from ..services import print_templates
from ..services._common import require_mapping
from ..services.errors import RuleViolation


def _query_document_type(request):
    value = request.query_params.get("document_type")
    if not value:
        raise RuleViolation("document_type query parameter is required.")
    return value


class PrintTemplateView(APIView):
    def get(self, request):
        template = print_templates.get_print_template(request.user, _query_document_type(request))
        return Response(print_template_payload(template))

    def put(self, request):
        body = require_mapping(request.data)
        template = print_templates.save_print_template(
            request.user, body.get("document_type"), body.get("config")
        )
        return Response(print_template_payload(template))

    def delete(self, request):
        print_templates.reset_print_template(request.user, _query_document_type(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PrintPresetFactoryDefaultView(APIView):
    def get(self, request):
        return Response(print_templates.get_factory_print_template(_query_document_type(request)))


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
