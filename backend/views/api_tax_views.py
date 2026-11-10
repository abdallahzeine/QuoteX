from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import page_envelope
from backend.payloads.taxes import tax_payload
from backend.services import taxes


class TaxListCreateView(APIView):
    def get(self, request):
        search = (request.query_params.get("q") or request.query_params.get("search") or "").strip()
        page = request.query_params.get("page") or 1
        results = taxes.list_taxes(search=search, page=page)
        return Response(page_envelope(results, tax_payload))

    def post(self, request):
        tax = taxes.create_tax(request.data)
        return Response(tax_payload(tax), status=status.HTTP_201_CREATED)


class TaxDetailView(APIView):
    def put(self, request, tax_id):
        return Response(tax_payload(taxes.update_tax(tax_id, request.data)))

    patch = put

    def delete(self, request, tax_id):
        taxes.delete_tax(tax_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaxToggleView(APIView):
    def post(self, request, tax_id):
        return Response(tax_payload(taxes.set_tax_active(tax_id)))


urlpatterns = [
    path("api/taxes/", TaxListCreateView.as_view(), name="api_tax_list"),
    path("api/taxes/<int:tax_id>/", TaxDetailView.as_view(), name="api_tax_detail"),
    path(
        "api/taxes/<int:tax_id>/toggle/",
        TaxToggleView.as_view(),
        name="api_tax_toggle",
    ),
]
