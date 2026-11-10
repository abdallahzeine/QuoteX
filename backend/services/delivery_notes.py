from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from backend.models import DeliveryNote, DeliveryNoteItem, DocumentCounter, Quote, SalesOrder

from ._common import get_or_not_found, paginate, parse_date
from .errors import RuleViolation


__all__ = [
    "list_delivery_notes",
    "get_delivery_note",
    "create_delivery_note_from_sales_order",
    "create_delivery_note_from_quote",
    "mark_delivered",
    "mark_undelivered",
    "revert_delivery_note",
]

PAGE_SIZE = 10


def list_delivery_notes(customer="", status="", date_from=None, date_to=None, page=1):
    notes = DeliveryNote.objects.select_related(
        "sales_order__customer_profile", "quote__customer_profile"
    ).order_by("-created_at")
    if customer:
        notes = notes.filter(
            Q(sales_order__customer_profile__name__icontains=customer)
            | Q(quote__customer_profile__name__icontains=customer)
        )
    if status:
        notes = notes.filter(status=status)
    start, end = parse_date(date_from), parse_date(date_to)
    if start is not None:
        notes = notes.filter(created_at__date__gte=start)
    if end is not None:
        notes = notes.filter(created_at__date__lte=end)
    return paginate(notes, page, PAGE_SIZE)


def get_delivery_note(note_id):
    notes = DeliveryNote.objects.select_related(
        "sales_order__customer_profile",
        "sales_order__company_profile",
        "quote__customer_profile",
        "quote__company_profile",
    ).prefetch_related("items__product", "invoices")
    return get_or_not_found(notes, id=note_id)


def create_delivery_note_from_sales_order(order_id):
    source = get_or_not_found(SalesOrder.objects.prefetch_related("items"), id=order_id)
    return _create_delivery_note(source, sales_order=source)


def create_delivery_note_from_quote(quote_id):
    source = get_or_not_found(Quote.objects.prefetch_related("items"), id=quote_id)
    return _create_delivery_note(source, quote=source)


def _create_delivery_note(source, *, sales_order=None, quote=None):
    with transaction.atomic():
        note = DeliveryNote.objects.create(
            delivery_number=DocumentCounter.next_number("DN"),
            sales_order=sales_order,
            quote=quote,
        )
        DeliveryNoteItem.objects.bulk_create(
            [
                DeliveryNoteItem(
                    delivery_note=note,
                    product_id=item.product_id,
                    quantity=item.quantity,
                )
                for item in source.items.all()
            ]
        )
    return get_delivery_note(note.id)


def mark_delivered(note_id, received_by=""):
    if received_by is None:
        received_by = ""
    if not isinstance(received_by, str):
        raise RuleViolation("received_by must be a string.")
    received_by = received_by.strip()
    if len(received_by) > 100:
        raise RuleViolation("received_by must be at most 100 characters.")
    updated = DeliveryNote.objects.filter(id=note_id, status="pending").update(
        status="delivered", delivery_date=timezone.now(), received_by=received_by
    )
    if not updated:
        # F8 distinguishes a missing note from an existing note in the wrong state.
        raise RuleViolation("Delivery note already delivered.")
    return get_delivery_note(note_id)


def mark_undelivered(note_id):
    updated = DeliveryNote.objects.filter(id=note_id, status="delivered").update(
        status="pending", delivery_date=None, received_by=""
    )
    if not updated:
        # F8 distinguishes a missing note from an existing note in the wrong state.
        raise RuleViolation("Delivery note is already pending.")
    return get_delivery_note(note_id)


@transaction.atomic
def revert_delivery_note(note_id):
    note = get_or_not_found(DeliveryNote.objects.prefetch_related("invoices"), id=note_id)
    for invoice in note.invoices.all():
        invoice.delete()
    note.delete()
