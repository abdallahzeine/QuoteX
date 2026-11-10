from django.db import IntegrityError, transaction
from django.utils import timezone

from backend.models import DeliveryNote, DocumentCounter, Invoice, InvoiceItem, Quote, SalesOrder

from ._common import get_or_not_found, paginate, parse_date
from .errors import RuleViolation


__all__ = (
    "list_invoices",
    "get_invoice",
    "create_invoice_from_sales_order",
    "create_invoice_from_delivery_note",
    "create_invoice_from_quote",
    "mark_invoice_paid",
    "mark_invoice_unpaid",
    "revert_invoice",
)

PAGE_SIZE = 10


def list_invoices(customer="", status="", date_from=None, date_to=None, page=1):
    invoices = Invoice.objects.select_related(
        "sales_order", "quote", "customer_profile"
    ).prefetch_related("items").order_by("-created_at")
    if customer:
        invoices = invoices.filter(customer_profile__name__icontains=customer)
    if status:
        invoices = invoices.filter(status=status)
    start, end = parse_date(date_from), parse_date(date_to)
    if start is not None:
        invoices = invoices.filter(created_at__date__gte=start)
    if end is not None:
        invoices = invoices.filter(created_at__date__lte=end)
    return paginate(invoices, page, PAGE_SIZE)


def get_invoice(invoice_id):
    invoices = Invoice.objects.select_related(
        "sales_order", "quote", "delivery_note", "customer_profile",
        "company_profile", "tax_profile",
    ).prefetch_related("items__product")
    return get_or_not_found(invoices, id=invoice_id)


def create_invoice_from_sales_order(order_id, delivery_note_id=None):
    order = get_or_not_found(SalesOrder.objects.prefetch_related("items"), id=order_id)
    delivery_note = _resolve_delivery_note(delivery_note_id, order)
    return _create_invoice(order, delivery_note)


def _resolve_delivery_note(delivery_note_id, order):
    if delivery_note_id in (None, ""):
        return None
    try:
        return DeliveryNote.objects.get(id=delivery_note_id, sales_order_id=order.id)
    except (DeliveryNote.DoesNotExist, ValueError, TypeError):
        raise RuleViolation("Delivery note does not belong to this sales order.") from None


def create_invoice_from_delivery_note(note_id):
    notes = DeliveryNote.objects.select_related("sales_order", "quote").prefetch_related(
        "sales_order__items", "quote__items"
    )
    note = get_or_not_found(notes, id=note_id)
    source = note.sales_order or note.quote
    if source is None:
        raise RuleViolation("Delivery note has no source document.")
    return _create_invoice(source, note)


def create_invoice_from_quote(quote_id):
    quote = get_or_not_found(Quote.objects.prefetch_related("items"), id=quote_id)
    return _create_invoice(quote)


def _existing_source_invoice(source, source_link):
    alternate_link = (
        {"sales_order__quote_id": source.id}
        if isinstance(source, Quote)
        else {"quote_id": source.quote_id}
    )
    return (
        Invoice.objects.filter(**source_link).first()
        or Invoice.objects.filter(**alternate_link).first()
    )


def _duplicate_invoice(invoice_id):
    return RuleViolation(
        "Source document already has an invoice.", extra={"invoice": invoice_id}
    )


def _create_invoice(source, delivery_note=None):
    source_link = {"quote": source} if isinstance(source, Quote) else {"sales_order": source}
    try:
        with transaction.atomic():
            existing = _existing_source_invoice(source, source_link)
            if existing is not None:
                raise _duplicate_invoice(existing.id)
            invoice = Invoice.objects.create(
                invoice_number=DocumentCounter.next_number("INV"),
                delivery_note=delivery_note,
                company_profile_id=source.company_profile_id,
                customer_profile_id=source.customer_profile_id,
                tax_profile_id=source.tax_profile_id,
                tax_rate=source.tax_rate,
                **source_link,
            )
            _copy_invoice_items(source, invoice)
    except IntegrityError as exc:
        if str(exc) != f"UNIQUE constraint failed: {Invoice._meta.db_table}.sales_order_id":
            raise
        winner_id = Invoice.objects.filter(**source_link).values_list("id", flat=True).first()
        if winner_id is None:
            raise
        raise _duplicate_invoice(winner_id) from exc
    return get_invoice(invoice.id)


def _copy_invoice_items(source, invoice):
    InvoiceItem.objects.bulk_create(
        [
            InvoiceItem(
                invoice=invoice,
                product_id=item.product_id,
                unit_price=item.unit_price,
                cost_price=item.cost_price,
                quantity=item.quantity,
                total_price=item.total_price,
            )
            for item in source.items.all()
        ]
    )


# Default for payment fields the caller did not supply: keep the stored value.
_KEEP = object()


def _payment_value(value, name, current, max_length):
    if value is _KEEP:
        return current
    if value is None:
        return ""
    if not isinstance(value, str):
        raise RuleViolation(f"{name} must be a string.")
    if len(value) > max_length:
        raise RuleViolation(f"{name} must be at most {max_length} characters.")
    return value


def mark_invoice_paid(invoice_id, payment_method=_KEEP, payment_reference=_KEEP):
    """Mark an unpaid invoice as paid.

    Omit an argument to keep the stored value; pass None or "" to clear it.
    """
    invoice = get_or_not_found(Invoice, id=invoice_id)
    payment_method = _payment_value(
        payment_method, "payment_method", invoice.payment_method, 50
    )
    payment_reference = _payment_value(
        payment_reference, "payment_reference", invoice.payment_reference, 100
    )
    updated = Invoice.objects.filter(id=invoice_id, status="unpaid").update(
        status="paid",
        paid_at=timezone.now(),
        payment_method=payment_method,
        payment_reference=payment_reference,
    )
    if not updated:
        raise RuleViolation("Invoice is already paid.")
    return get_invoice(invoice_id)


def mark_invoice_unpaid(invoice_id):
    get_or_not_found(Invoice, id=invoice_id)
    updated = Invoice.objects.filter(id=invoice_id, status="paid").update(
        status="unpaid", paid_at=None, payment_method="", payment_reference=""
    )
    if not updated:
        raise RuleViolation("Invoice is already unpaid.")
    return get_invoice(invoice_id)


@transaction.atomic
def revert_invoice(invoice_id):
    invoice = get_or_not_found(Invoice, id=invoice_id)
    invoice.delete()
