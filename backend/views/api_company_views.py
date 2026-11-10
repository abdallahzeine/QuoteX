from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import page_envelope
from backend.payloads.companies import company_payload, company_stats_payload
from backend.services import companies


class CompanyListCreateView(APIView):
    def get(self, request):
        search = (request.query_params.get("q") or "").strip()
        status_filter = (request.query_params.get("status_filter") or "").strip()
        page = request.query_params.get("page") or 1
        results = companies.list_companies(search=search, status=status_filter, page=page)
        return Response(page_envelope(results, company_payload))

    def post(self, request):
        company = companies.create_company(request.data, request.FILES)
        return Response(company_payload(company), status=status.HTTP_201_CREATED)


class CompanyStatsView(APIView):
    def get(self, request, company_id):
        return Response(company_stats_payload(companies.get_company_stats(company_id)))


class CompanyDetailView(APIView):
    def get(self, request, company_id):
        return Response(company_payload(companies.get_company(company_id)))

    def put(self, request, company_id):
        company = companies.update_company(company_id, request.data, request.FILES)
        return Response(company_payload(company))

    patch = put

    def delete(self, request, company_id):
        force = request.query_params.get("force") in ("1", "true")
        companies.delete_company(company_id, force=force)
        return Response(status=status.HTTP_204_NO_CONTENT)


urlpatterns = [
    path("api/companies/", CompanyListCreateView.as_view(), name="api_company_list"),
    path(
        "api/companies/<int:company_id>/stats/",
        CompanyStatsView.as_view(),
        name="api_company_stats",
    ),
    path(
        "api/companies/<int:company_id>/",
        CompanyDetailView.as_view(),
        name="api_company_detail",
    ),
]
