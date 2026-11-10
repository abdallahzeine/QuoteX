from django.db import transaction

from backend.models import DocumentCounter, Quote, SalesOrder, SalesOrderItem

from ._common import get_or_not_found, paginate, parse_date
from .errors import RuleViolation
from .quotes import get_quote


__all__ = (
    "list_sales_orders",
    "get_sales_order",
    "create_sales_order_from_quote",
    "set_sales_order_status",
    "revert_sales_order",
)

PAGE_SIZE = 10


def list_sales_orders(customer="", status="", date_from=None, date_to=None, page=1):
    queryset = SalesOrder.objects.select_related(
        "customer_profile", "tax_profile"
    ).prefetch_related("items")
    if customer:
        queryset = queryset.filter(customer_profile__name__icontains=customer)
    if status:
        queryset = queryset.filter(status=status)
    start_date = parse_date(date_from)
    end_date = parse_date(date_to)
    if start_date:
        queryset = queryset.filter(created_at__date__gte=start_date)
    if end_date:
        queryset = queryset.filter(created_at__date__lte=end_date)
    return paginate(queryset.order_by("-created_at"), page, PAGE_SIZE)


def get_sales_order(order_id):
    queryset = SalesOrder.objects.select_related(
        "customer_profile", "company_profile", "tax_profile", "quote", "invoice"
    ).prefetch_related("items__product", "delivery_notes")
    return get_or_not_found(queryset, id=order_id)


@transaction.atomic
def set_sales_order_status(order_id, status):
    if status == "fulfilled":
        previous_status = "confirmed"
    elif status == "confirmed":
        previous_status = "fulfilled"
    else:
        raise RuleViolation("Sales order status must be fulfilled or confirmed.")

    # F8: A missing order still uses the legacy wrong-state response.
    updated = SalesOrder.objects.filter(id=order_id, status=previous_status).update(status=status)
    if not updated:
        raise RuleViolation(f"Sales order is already {status}.")
    return get_sales_order(order_id)


def _copy_quote_items(quote, order):
    SalesOrderItem.objects.bulk_create([
        SalesOrderItem(
            sales_order=order,
            product_id=item.product_id,
            unit_price=item.unit_price,
            cost_price=item.cost_price,
            quantity=item.quantity,
            total_price=item.total_price,
        )
        for item in quote.items.all()
    ])


def create_sales_order_from_quote(quote_id):
    quote = get_or_not_found(Quote.objects.prefetch_related("items"), id=quote_id)
    with transaction.atomic():
        existing = getattr(quote, "sales_order", None)
        if existing is not None:
            raise RuleViolation(
                "Quote already converted to a sales order.",
                extra={"sales_order": existing.id},
            )
        # F11: A race on the unique quote constraint still propagates.
        order = SalesOrder.objects.create(
            order_number=DocumentCounter.next_number("SO"),
            quote=quote,
            company_profile=quote.company_profile,
            customer_profile=quote.customer_profile,
            tax_profile=quote.tax_profile,
            tax_rate=quote.tax_rate,
        )
        _copy_quote_items(quote, order)
    return get_sales_order(order.id)


def revert_sales_order(order_id):
    order = get_or_not_found(
        SalesOrder.objects.prefetch_related("delivery_notes", "invoice"),
        id=order_id,
    )
    quote_id = order.quote_id
    with transaction.atomic():
        invoice = getattr(order, "invoice", None)
        if invoice is not None:
            invoice.delete()
        for note in order.delivery_notes.all():
            for linked_invoice in note.invoices.all():
                linked_invoice.delete()
            note.delete()
        order.delete()
    return get_quote(quote_id)
