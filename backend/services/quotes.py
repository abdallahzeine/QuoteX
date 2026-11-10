from dataclasses import dataclass

from django.db import transaction

from backend.models import Company, Quote, QuoteItem, Tax

from . import _quote_input, customers, products
from ._common import get_or_not_found, paginate, parse_date, require_mapping
from .errors import RuleViolation


__all__ = (
    "list_quotes",
    "get_quote",
    "quote_form_options",
    "create_quote",
    "update_quote",
    "set_quote_status",
    "delete_quote",
)

PAGE_SIZE = 10


@dataclass(frozen=True)
class QuoteFormOptions:
    customers: tuple
    companies: tuple
    tax_profiles: tuple
    manufacturers: list[str]


def _quote_qs():
    return Quote.objects.select_related(
        "customer_profile", "company_profile", "tax_profile", "sales_order"
    ).prefetch_related("items__product", "delivery_notes", "invoices")


def list_quotes(customer="", date_from=None, date_to=None, page=1):
    queryset = Quote.objects.select_related(
        "customer_profile", "tax_profile"
    ).prefetch_related("items")
    if customer:
        queryset = queryset.filter(customer_profile__name__icontains=customer)
    start_date = parse_date(date_from)
    end_date = parse_date(date_to)
    if start_date:
        queryset = queryset.filter(quote_date__date__gte=start_date)
    if end_date:
        queryset = queryset.filter(quote_date__date__lte=end_date)
    return paginate(queryset.order_by("-created_at"), page, PAGE_SIZE)


def get_quote(quote_id):
    return get_or_not_found(_quote_qs(), id=quote_id)


def quote_form_options():
    return QuoteFormOptions(
        customers=customers.search_customers(limit=None),
        companies=tuple(Company.objects.filter(is_active=True).order_by("name")),
        tax_profiles=tuple(Tax.objects.filter(is_active=True).order_by("name")),
        manufacturers=products.list_manufacturers(),
    )


def _set_quote_fields(quote, data):
    quote.customer_profile = data.customer
    quote.company_profile = data.company
    quote.tax_profile = data.tax_profile
    quote.tax_rate = data.tax_rate
    quote.save()


def _create_items(quote, items):
    QuoteItem.objects.bulk_create([
        QuoteItem(
            quote=quote,
            product=item.product,
            unit_price=item.unit_price,
            cost_price=item.cost_price,
            quantity=item.quantity,
            total_price=item.total_price,
        )
        for item in items
    ])


def create_quote(data):
    with transaction.atomic():
        parsed = _quote_input.parse(require_mapping(data))
        quote = Quote()
        _set_quote_fields(quote, parsed)
        _create_items(quote, parsed.items)
    return get_quote(quote.id)


def update_quote(quote_id, data):
    with transaction.atomic():
        quote = get_or_not_found(Quote, id=quote_id)
        data = require_mapping(data)
        if (
            getattr(quote, "sales_order", None) is not None
            or quote.delivery_notes.exists()
            or quote.invoices.exists()
        ):
            raise RuleViolation(
                "Quote is locked because it has been converted. "
                "Revert the linked documents to edit it."
            )
        parsed = _quote_input.parse(data)
        _set_quote_fields(quote, parsed)
        quote.items.all().delete()
        _create_items(quote, parsed.items)
    return get_quote(quote.id)


@transaction.atomic
def set_quote_status(quote_id, status):
    if status not in ("accepted", "active"):
        raise RuleViolation("Quote status must be accepted or active.")
    quote = get_or_not_found(Quote, id=quote_id)
    if quote.status != status:
        quote.status = status
        quote.save(update_fields=["status"])
    return get_quote(quote.id)


@transaction.atomic
def delete_quote(quote_id):
    quote = get_or_not_found(Quote, id=quote_id)
    if getattr(quote, "sales_order", None) is not None:
        raise RuleViolation("Cannot delete a quote that has been converted to a sales order.")
    if quote.delivery_notes.exists() or quote.invoices.exists():
        raise RuleViolation(
            "Cannot delete a quote that has been converted to a delivery note or invoice."
        )
    quote.delete()
