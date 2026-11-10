from dataclasses import dataclass
from datetime import datetime

from django.db import transaction
from django.db.models import DecimalField, Q, Sum
from django.db.models.functions import Coalesce

from backend.forms.company_forms import company_form
from backend.models import Company

from ._common import form_errors, get_or_not_found, paginate
from .errors import Conflict, ValidationFailed


__all__ = (
    "list_companies", "get_company", "get_company_stats", "create_company",
    "update_company", "delete_company",
)

PAGE_SIZE = 9


@dataclass(frozen=True)
class CompanyStats:
    quotes: dict
    sales_orders: dict
    invoices: dict
    created_at: datetime | None


def list_companies(search="", status="", page=1):
    companies = Company.objects.all()
    if search:
        companies = companies.filter(
            Q(name__icontains=search)
            | Q(email__icontains=search)
            | Q(tax_code__icontains=search)
            | Q(commercial_registration__icontains=search)
            | Q(city__icontains=search)
            | Q(country__icontains=search)
            | Q(phone__icontains=search)
        )
    if status in ("active", "inactive"):
        companies = companies.filter(is_active=status == "active")
    return paginate(companies.order_by("-is_active", "name"), page, PAGE_SIZE)


def get_company(company_id):
    return get_or_not_found(Company, id=company_id)


def _document_stats(queryset):
    total = queryset.aggregate(
        total=Coalesce(Sum("items__total_price"), 0, output_field=DecimalField())
    )["total"]
    return {"count": queryset.count(), "total": total or 0}


def get_company_stats(company_id):
    company = get_company(company_id)
    invoices = _document_stats(company.invoices)
    invoices["paid"] = company.invoices.filter(status="paid").count()
    return CompanyStats(
        quotes=_document_stats(company.quotes),
        sales_orders=_document_stats(company.sales_orders),
        invoices=invoices,
        created_at=company.created_at,
    )


def _save_company(data, files, instance=None):
    # F9: the legacy form sets an omitted is_active checkbox to false.
    form = company_form(data=data, files=files, instance=instance)
    if not form.is_valid():
        raise ValidationFailed(form_errors(form))
    return form.save()


@transaction.atomic
def create_company(data, files=None):
    return _save_company(data, files)


@transaction.atomic
def update_company(company_id, data, files=None):
    return _save_company(data, files, get_company(company_id))


@transaction.atomic
def delete_company(company_id, force=False):
    company = get_company(company_id)
    stats = {
        "quotes": company.quotes.count(),
        "sales_orders": company.sales_orders.count(),
        "invoices": company.invoices.count(),
    }
    linked = any(stats.values())
    if linked and not force:
        raise Conflict(
            f'Cannot delete company "{company.name}" because it has linked documents.',
            code="restricted",
            extra={"stats": stats},
        )
    if linked:
        company.quotes.update(company_profile=None)
        company.sales_orders.update(company_profile=None)
        company.invoices.update(company_profile=None)
    company.delete()
