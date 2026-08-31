from django.core.paginator import Paginator
from django.db.models import DecimalField, Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..froms import company_form
from ..models import Company

PAGE_SIZE = 9


def _company_payload(company):
    return {
        "id": company.id,
        "name": company.name,
        "email": company.email or "",
        "phone": company.phone or "",
        "tax_code": company.tax_code or "",
        "commercial_registration": company.commercial_registration or "",
        "terms": company.terms or "",
        "street": company.street or "",
        "building": company.building or "",
        "area": company.area or "",
        "post_code": company.post_code or "",
        "add_no": company.add_no or "",
        "country": company.country or "",
        "city": company.city or "",
        "short_address": company.short_address or "",
        "website": company.website or "",
        "logo": company.logo.url if company.logo else None,
        "is_active": company.is_active,
    }


def _form_errors(form):
    return {field: [str(e) for e in errors] for field, errors in form.errors.items()}


def _company_stats(company):
    """Count of documents linked to a company profile (the delete restriction)."""
    return {
        "quotes": company.quotes.count(),
        "sales_orders": company.sales_orders.count(),
        "invoices": company.invoices.count(),
    }


def _filter_companies(search_query="", status_filter=""):
    companies = Company.objects.all()
    if search_query:
        companies = companies.filter(
            Q(name__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(tax_code__icontains=search_query)
            | Q(commercial_registration__icontains=search_query)
            | Q(city__icontains=search_query)
            | Q(country__icontains=search_query)
            | Q(phone__icontains=search_query)
        )
    if status_filter == "active":
        companies = companies.filter(is_active=True)
    elif status_filter == "inactive":
        companies = companies.filter(is_active=False)
    return companies.order_by("-is_active", "name")


class CompanyListCreateView(APIView):
    """List (search + status + pagination) and create companies (multipart OK)."""

    def get(self, request):
        search = (request.query_params.get("q") or "").strip()
        status_filter = (request.query_params.get("status_filter") or "").strip()
        qs = _filter_companies(search, status_filter)
        paginator = Paginator(qs, PAGE_SIZE)
        page = paginator.get_page(request.query_params.get("page") or 1)
        return Response(
            {
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "page_size": PAGE_SIZE,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
                "results": [_company_payload(c) for c in page],
            }
        )

    def post(self, request):
        form = company_form(data=request.data, files=request.FILES)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        company = form.save()
        return Response(_company_payload(company), status=status.HTTP_201_CREATED)


class CompanyStatsView(APIView):
    """Basic stats for a company: linked document counts and totals."""

    def get(self, request, company_id):
        company = get_object_or_404(Company, id=company_id)

        def totals(qs):
            """Sum of item subtotals for a document queryset."""
            return float(
                qs.aggregate(
                    total=Coalesce(
                        Sum("items__total_price"), 0, output_field=DecimalField()
                    )
                )["total"]
                or 0
            )

        return Response(
            {
                "quotes": {
                    "count": company.quotes.count(),
                    "total": totals(company.quotes),
                },
                "sales_orders": {
                    "count": company.sales_orders.count(),
                    "total": totals(company.sales_orders),
                },
                "invoices": {
                    "count": company.invoices.count(),
                    "total": totals(company.invoices),
                    "paid": company.invoices.filter(status="paid").count(),
                },
                "created_at": (
                    company.created_at.isoformat() if company.created_at else None
                ),
            }
        )


class CompanyDetailView(APIView):
    """Retrieve, update (multipart OK), and protected delete."""

    def get(self, request, company_id):
        company = get_object_or_404(Company, id=company_id)
        return Response(_company_payload(company))

    def put(self, request, company_id):
        return self._update(request, company_id)

    def patch(self, request, company_id):
        return self._update(request, company_id)

    def _update(self, request, company_id):
        company = get_object_or_404(Company, id=company_id)
        form = company_form(data=request.data, files=request.FILES, instance=company)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        company = form.save()
        return Response(_company_payload(company))

    def delete(self, request, company_id):
        company = get_object_or_404(Company, id=company_id)
        stats = _company_stats(company)
        linked = {key: value for key, value in stats.items() if value > 0}
        force = request.query_params.get("force") in ("1", "true")
        if linked and not force:
            return Response(
                {
                    "detail": (
                        f'Cannot delete company "{company.name}" '
                        "because it has linked documents."
                    ),
                    "code": "restricted",
                    "stats": stats,
                },
                status=status.HTTP_409_CONFLICT,
            )
        if linked:
            # Force delete: unlink the company profile from its documents
            # (all three FKs are nullable), then remove the company completely.
            company.quotes.update(company_profile=None)
            company.sales_orders.update(company_profile=None)
            company.invoices.update(company_profile=None)
        company.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# Module list only — not wired into backend/urls.py yet.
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
