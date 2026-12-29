from datetime import datetime

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import (
    DeliveryNote,
    DeliveryNoteItem,
    DocumentCounter,
    Quote,
    item_snapshot_dict,
    product_snapshot_dict,
)
from .api_payloads import (
    MAX_DB_INT,
    PAGE_SIZE,
    _quote_company_payload,
    _quote_customer_payload,
    parse_strict_int,
)


def _dn_item_payload(item):
    return {
        "id": item.id,
        "product": {
            "id": item.product_id,
            "name": item.product_name,
            "model_number": item.product_model_number,
            "manfacturer": item.product_manufacturer,
            "description": item.product_description,
        },
        "quantity": item.quantity,
    }


def _dn_list_payload(note):
    return {
        "id": note.id,
        "delivery_number": note.delivery_number,
        "quote": {"id": note.quote_id},
        "customer": _quote_customer_payload(note.quote),
        "status": note.status,
        "delivery_date": note.delivery_date.isoformat() if note.delivery_date else None,
        "created_at": note.created_at.isoformat() if note.created_at else None,
    }


def _dn_detail_payload(note):
    items = list(note.items.all())
    return {
        "id": note.id,
        "delivery_number": note.delivery_number,
        "quote": {"id": note.quote_id},
        "customer": _quote_customer_payload(note.quote),
        "company": _quote_company_payload(note.quote),
        "status": note.status,
        "delivery_date": note.delivery_date.isoformat() if note.delivery_date else None,
        "received_by": note.received_by,
        "created_at": note.created_at.isoformat() if note.created_at else None,
        "items": [_dn_item_payload(i) for i in items],
    }


def _dn_qs():
    return DeliveryNote.objects.select_related(
        "quote", "quote__company_profile"
    ).prefetch_related("items")


def _get_or_404_int(qs, obj_id):
    if obj_id <= 0 or obj_id > MAX_DB_INT:
        raise Http404
    return get_object_or_404(qs, id=obj_id)


def _matching_notes(qs, text):
    """Notes found by their number or quote number, customer, phone, or a
    line's saved name or model."""
    lines = DeliveryNoteItem.objects.filter(
        Q(product_name__icontains=text) | Q(product_model_number__icontains=text),
        delivery_note=OuterRef("pk"),
    )
    match = (
        Q(quote__customer_name__icontains=text)
        | Q(quote__customer_phone__icontains=text)
        | Exists(lines)
    )
    # "DN-5" is the note's number, "#5" the quote's, and "5" may be either.
    # "DN-2026-0005" and "2026-0005" are read as written.
    upper = text.upper()
    number = parse_strict_int(upper.removeprefix("DN-").removeprefix("#"))
    if number is not None and 0 < number <= MAX_DB_INT:
        if not upper.startswith("#"):
            match |= Q(delivery_number__endswith=f"-{number:04d}")
        if not upper.startswith("DN-"):
            match |= Q(quote_id=number)
    elif "-" in text:
        match |= Q(delivery_number__icontains=text)
    return qs.filter(match)


class DeliveryNoteListView(APIView):
    def get(self, request):
        qs = DeliveryNote.objects.select_related("quote")
        search = (request.query_params.get("search") or "").strip()
        customer_id = (request.query_params.get("customer_id") or "").strip()
        note_status = (request.query_params.get("status") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()

        if search:
            qs = _matching_notes(qs, search)
        if customer_id:
            cid = parse_strict_int(customer_id)
            if cid is not None and 0 < cid <= MAX_DB_INT:
                qs = qs.filter(quote__customer_profile_id=cid)
            else:
                qs = qs.none()
        if note_status:
            qs = qs.filter(status=note_status)
        if date_from:
            try:
                d = datetime.strptime(date_from, "%Y-%m-%d").date()
                qs = qs.filter(created_at__date__gte=d)
            except ValueError:
                pass
        if date_to:
            try:
                d = datetime.strptime(date_to, "%Y-%m-%d").date()
                qs = qs.filter(created_at__date__lte=d)
            except ValueError:
                pass

        qs = qs.order_by("-created_at")
        paginator = Paginator(qs, PAGE_SIZE)
        page = paginator.get_page(request.query_params.get("page") or 1)
        return Response(
            {
                "results": [_dn_list_payload(n) for n in page],
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "page_size": PAGE_SIZE,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
                "customer_id": customer_id,
                "status": note_status,
                "date_from": date_from,
                "date_to": date_to,
            }
        )


class DeliveryNoteDetailView(APIView):
    def get(self, request, note_id):
        note = _get_or_404_int(_dn_qs(), note_id)
        return Response(_dn_detail_payload(note))


class DeliveryNoteDeliverView(APIView):
    def post(self, request, note_id):
        if note_id <= 0 or note_id > MAX_DB_INT:
            raise Http404
        received_by = request.data.get("received_by", "")
        if received_by is None:
            received_by = ""
        if not isinstance(received_by, str):
            return Response(
                {"detail": "received_by must be a string."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        received_by = received_by.strip()
        if len(received_by) > 100:
            return Response(
                {"detail": "received_by must be at most 100 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        updated = DeliveryNote.objects.filter(id=note_id, status="pending").update(
            status="delivered", delivery_date=timezone.now(), received_by=received_by
        )
        if not updated:
            return Response(
                {"detail": "Delivery note already delivered."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        note = _get_or_404_int(_dn_qs(), note_id)
        return Response(_dn_detail_payload(note))


class DeliveryNoteUndeliverView(APIView):
    def post(self, request, note_id):
        if note_id <= 0 or note_id > MAX_DB_INT:
            raise Http404
        updated = DeliveryNote.objects.filter(id=note_id, status="delivered").update(
            status="pending", delivery_date=None, received_by=""
        )
        if not updated:
            return Response(
                {"detail": "Delivery note is already pending."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        note = _get_or_404_int(_dn_qs(), note_id)
        return Response(_dn_detail_payload(note))


class QuoteConvertToDeliveryNoteView(APIView):
    """Create a delivery note from a quote (one delivery note per quote)."""

    def post(self, request, quote_id):
        with transaction.atomic():
            quote = _get_or_404_int(
                Quote.objects.prefetch_related("items__product"), quote_id
            )
            existing = quote.delivery_notes.order_by("id").first()
            if existing:
                return Response(
                    {
                        "detail": (
                            f"This quote already has a delivery note "
                            f"({existing.delivery_number})."
                        ),
                        "delivery_note": {
                            "id": existing.id,
                            "delivery_number": existing.delivery_number,
                        },
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            note = DeliveryNote.objects.create(
                delivery_number=DocumentCounter.next_number("DN"),
                quote=quote,
            )
            DeliveryNoteItem.objects.bulk_create(
                [
                    DeliveryNoteItem(
                        delivery_note=note,
                        product=item.product,
                        **(
                            item_snapshot_dict(item)
                            if item.product_name
                            else product_snapshot_dict(item.product)
                        ),
                        quantity=item.quantity,
                    )
                    for item in quote.items.all()
                ]
            )
        note = _get_or_404_int(_dn_qs(), note.id)
        return Response(_dn_detail_payload(note), status=status.HTTP_201_CREATED)


class DeliveryNoteRevertView(APIView):
    """Delete a pending delivery note."""

    def post(self, request, note_id):
        with transaction.atomic():
            note = _get_or_404_int(DeliveryNote, note_id)
            if note.status == "delivered":
                return Response(
                    {
                        "detail": (
                            "Cannot delete a delivered delivery note. "
                            "Mark it as pending first."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            note.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


urlpatterns = [
    path(
        "api/delivery-notes/",
        DeliveryNoteListView.as_view(),
        name="api_delivery_note_list",
    ),
    path(
        "api/delivery-notes/<int:note_id>/",
        DeliveryNoteDetailView.as_view(),
        name="api_delivery_note_detail",
    ),
    path(
        "api/quotes/<int:quote_id>/convert-to-delivery-note/",
        QuoteConvertToDeliveryNoteView.as_view(),
        name="api_quote_convert_to_delivery_note",
    ),
    path(
        "api/delivery-notes/<int:note_id>/deliver/",
        DeliveryNoteDeliverView.as_view(),
        name="api_delivery_note_deliver",
    ),
    path(
        "api/delivery-notes/<int:note_id>/undeliver/",
        DeliveryNoteUndeliverView.as_view(),
        name="api_delivery_note_undeliver",
    ),
    path(
        "api/delivery-notes/<int:note_id>/revert/",
        DeliveryNoteRevertView.as_view(),
        name="api_delivery_note_revert",
    ),
]
