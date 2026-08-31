from datetime import datetime

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import DeliveryNote, DeliveryNoteItem, DocumentCounter, Quote, SalesOrder
from .api_payloads import PAGE_SIZE, _company_brief, _customer_brief


def _dn_product_brief(product):
    return {
        "id": product.id,
        "name": product.name,
        "model_number": product.model_number or "",
        "manfacturer": product.manfacturer or "",
    }


def _dn_item_payload(item):
    return {
        "id": item.id,
        "product": _dn_product_brief(item.product),
        "quantity": item.quantity,
    }


def _dn_sales_order_brief(note):
    order = note.sales_order
    if order is None:
        return None
    return {
        "id": order.id,
        "order_number": order.order_number,
    }


def _dn_quote_brief(note):
    quote = note.quote
    if quote is None:
        return None
    return {"id": quote.id}


def _dn_list_payload(note):
    source = note.sales_order or note.quote
    return {
        "id": note.id,
        "delivery_number": note.delivery_number,
        "sales_order": _dn_sales_order_brief(note),
        "quote": _dn_quote_brief(note),
        "customer": _customer_brief(source.customer_profile),
        "status": note.status,
        "delivery_date": note.delivery_date.isoformat() if note.delivery_date else None,
        "created_at": note.created_at.isoformat() if note.created_at else None,
    }


def _dn_detail_payload(note):
    items = list(note.items.select_related("product").all())
    source = note.sales_order or note.quote
    company = note.sales_order.company_profile if note.sales_order else note.quote.company_profile
    return {
        "id": note.id,
        "delivery_number": note.delivery_number,
        "sales_order": _dn_sales_order_brief(note),
        "quote": _dn_quote_brief(note),
        "customer": _customer_brief(source.customer_profile),
        "company": _company_brief(company),
        "status": note.status,
        "delivery_date": note.delivery_date.isoformat() if note.delivery_date else None,
        "received_by": note.received_by,
        "created_at": note.created_at.isoformat() if note.created_at else None,
        "items": [_dn_item_payload(i) for i in items],
        "invoices": [
            {
                "id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "status": invoice.status,
            }
            for invoice in note.invoices.all()
        ],
    }


def _dn_qs():
    return DeliveryNote.objects.select_related(
        "sales_order__customer_profile",
        "sales_order__company_profile",
        "quote__customer_profile",
        "quote__company_profile",
    ).prefetch_related("items__product", "invoices")


class DeliveryNoteListView(APIView):
    def get(self, request):
        qs = DeliveryNote.objects.select_related(
            "sales_order__customer_profile", "quote__customer_profile"
        )
        customer = (request.query_params.get("customer") or "").strip()
        note_status = (request.query_params.get("status") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()

        if customer:
            qs = qs.filter(
                Q(sales_order__customer_profile__name__icontains=customer)
                | Q(quote__customer_profile__name__icontains=customer)
            )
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
                "customer": customer,
                "status": note_status,
                "date_from": date_from,
                "date_to": date_to,
            }
        )


class DeliveryNoteDetailView(APIView):
    def get(self, request, note_id):
        note = get_object_or_404(_dn_qs(), id=note_id)
        return Response(_dn_detail_payload(note))


class SalesOrderCreateDeliveryNoteView(APIView):
    def post(self, request, order_id):
        order = get_object_or_404(
            SalesOrder.objects.prefetch_related("items__product"), id=order_id
        )
        with transaction.atomic():
            note = DeliveryNote.objects.create(
                delivery_number=DocumentCounter.next_number("DN"),
                sales_order=order,
            )
            DeliveryNoteItem.objects.bulk_create(
                [
                    DeliveryNoteItem(
                        delivery_note=note,
                        product=item.product,
                        quantity=item.quantity,
                    )
                    for item in order.items.all()
                ]
            )
        note = get_object_or_404(_dn_qs(), id=note.id)
        return Response(_dn_detail_payload(note), status=status.HTTP_201_CREATED)


class DeliveryNoteDeliverView(APIView):
    def post(self, request, note_id):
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
        note = get_object_or_404(_dn_qs(), id=note_id)
        return Response(_dn_detail_payload(note))


class DeliveryNoteUndeliverView(APIView):
    def post(self, request, note_id):
        updated = DeliveryNote.objects.filter(id=note_id, status="delivered").update(
            status="pending", delivery_date=None, received_by=""
        )
        if not updated:
            return Response(
                {"detail": "Delivery note is already pending."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        note = get_object_or_404(_dn_qs(), id=note_id)
        return Response(_dn_detail_payload(note))


class QuoteConvertToDeliveryNoteView(APIView):
    """Free chain: create a delivery note straight from a quote."""

    def post(self, request, quote_id):
        quote = get_object_or_404(
            Quote.objects.prefetch_related("items__product"), id=quote_id
        )
        with transaction.atomic():
            note = DeliveryNote.objects.create(
                delivery_number=DocumentCounter.next_number("DN"),
                quote=quote,
            )
            DeliveryNoteItem.objects.bulk_create(
                [
                    DeliveryNoteItem(
                        delivery_note=note,
                        product=item.product,
                        quantity=item.quantity,
                    )
                    for item in quote.items.all()
                ]
            )
        note = get_object_or_404(_dn_qs(), id=note.id)
        return Response(_dn_detail_payload(note), status=status.HTTP_201_CREATED)


class DeliveryNoteRevertView(APIView):
    """Free chain: delete a delivery note and any invoices attached to it."""

    def post(self, request, note_id):
        note = get_object_or_404(
            DeliveryNote.objects.prefetch_related("invoices"), id=note_id
        )
        with transaction.atomic():
            for inv in note.invoices.all():
                inv.delete()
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
        "api/sales-orders/<int:order_id>/create-delivery-note/",
        SalesOrderCreateDeliveryNoteView.as_view(),
        name="api_sales_order_create_delivery_note",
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
