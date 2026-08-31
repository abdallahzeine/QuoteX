from datetime import datetime

from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import DeliveryNote, DocumentCounter, Invoice, InvoiceItem, Quote, SalesOrder
from .api_payloads import (
    PAGE_SIZE,
    _company_brief,
    _customer_brief,
    _money,
    _rate,
    _tax_brief,
)


def _invoice_product_brief(product):
    return {
        "id": product.id,
        "name": product.name,
        "model_number": product.model_number or "",
        "manfacturer": product.manfacturer or "",
    }


def _invoice_item_payload(item):
    return {
        "id": item.id,
        "product": _invoice_product_brief(item.product),
        "unit_price": _money(item.unit_price),
        "quantity": item.quantity,
        "total_price": _money(item.total_price),
    }


def _sales_order_brief(order):
    if order is None:
        return None
    return {"id": order.id, "order_number": order.order_number}


def _quote_brief(quote):
    if quote is None:
        return None
    return {"id": quote.id}


def _delivery_note_brief(note):
    if note is None:
        return None
    return {
        "id": note.id,
        "delivery_number": note.delivery_number,
    }


def _invoice_list_payload(invoice):
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "sales_order": _sales_order_brief(invoice.sales_order),
        "quote": _quote_brief(invoice.quote),
        "customer": _customer_brief(invoice.customer_profile),
        "status": invoice.status,
        "total": _money(invoice.total()),
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
    }


def _invoice_detail_payload(invoice):
    items = list(invoice.items.select_related("product").all())
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "sales_order": _sales_order_brief(invoice.sales_order),
        "quote": _quote_brief(invoice.quote),
        "delivery_note": _delivery_note_brief(invoice.delivery_note),
        "customer": _customer_brief(invoice.customer_profile),
        "company": _company_brief(invoice.company_profile),
        "tax_profile": _tax_brief(invoice.tax_profile),
        "tax_rate": _rate(invoice.tax_rate),
        "effective_tax_rate": _rate(invoice.get_effective_tax_rate()),
        "effective_tax_rate_percentage": float(
            invoice.get_effective_tax_rate_percentage()
        ),
        "tax_display_name": invoice.get_tax_display_name(),
        "status": invoice.status,
        "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
        "payment_method": invoice.payment_method,
        "payment_reference": invoice.payment_reference,
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
        "items": [_invoice_item_payload(item) for item in items],
        "subtotal": _money(invoice.subtotal()),
        "tax_amount": _money(invoice.tax_amount()),
        "total": _money(invoice.total()),
    }


def _invoice_qs():
    return Invoice.objects.select_related(
        "sales_order",
        "quote",
        "delivery_note",
        "customer_profile",
        "company_profile",
        "tax_profile",
    ).prefetch_related("items__product")


def _duplicate_invoice_response(invoice):
    return Response(
        {
            "detail": "Source document already has an invoice.",
            "invoice": invoice.id,
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


def _resolve_delivery_note(request, order):
    delivery_note_id = request.data.get("delivery_note")
    if delivery_note_id in (None, ""):
        return None, None
    try:
        delivery_note = DeliveryNote.objects.get(
            id=delivery_note_id, sales_order_id=order.id
        )
    except (DeliveryNote.DoesNotExist, ValueError, TypeError):
        return None, Response(
            {"detail": "Delivery note does not belong to this sales order."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return delivery_note, None


def _create_invoice(order, delivery_note=None, quote=None):
    with transaction.atomic():
        if quote is not None:
            existing = Invoice.objects.filter(quote_id=quote.id).first()
            if existing is not None:
                return existing, False
            invoice = Invoice.objects.create(
                invoice_number=DocumentCounter.next_number("INV"),
                quote=quote,
                delivery_note=delivery_note,
                company_profile=quote.company_profile,
                customer_profile=quote.customer_profile,
                tax_profile=quote.tax_profile,
                tax_rate=quote.tax_rate,
            )
            items = quote.items.all()
        else:
            existing = Invoice.objects.filter(sales_order_id=order.id).first()
            if existing is not None:
                return existing, False
            invoice = Invoice.objects.create(
                invoice_number=DocumentCounter.next_number("INV"),
                sales_order=order,
                delivery_note=delivery_note,
                company_profile=order.company_profile,
                customer_profile=order.customer_profile,
                tax_profile=order.tax_profile,
                tax_rate=order.tax_rate,
            )
            items = order.items.all()
        InvoiceItem.objects.bulk_create(
            [
                InvoiceItem(
                    invoice=invoice,
                    product=item.product,
                    unit_price=item.unit_price,
                    cost_price=item.cost_price,
                    quantity=item.quantity,
                    total_price=item.total_price,
                )
                for item in items
            ]
        )
    return invoice, True


def _payment_value(data, name, current, max_length):
    value = data.get(name, current)
    if value is None:
        value = ""
    if not isinstance(value, str):
        return None, Response(
            {"detail": f"{name} must be a string."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if len(value) > max_length:
        return None, Response(
            {"detail": f"{name} must be at most {max_length} characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return value, None


class InvoiceListView(APIView):
    def get(self, request):
        qs = Invoice.objects.select_related(
            "sales_order", "quote", "customer_profile"
        ).prefetch_related("items")
        customer = (request.query_params.get("customer") or "").strip()
        invoice_status = (request.query_params.get("status") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()

        if customer:
            qs = qs.filter(customer_profile__name__icontains=customer)
        if invoice_status:
            qs = qs.filter(status=invoice_status)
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
                "results": [_invoice_list_payload(invoice) for invoice in page],
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "page_size": PAGE_SIZE,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
                "customer": customer,
                "status": invoice_status,
                "date_from": date_from,
                "date_to": date_to,
            }
        )


class InvoiceDetailView(APIView):
    def get(self, request, invoice_id):
        invoice = get_object_or_404(_invoice_qs(), id=invoice_id)
        return Response(_invoice_detail_payload(invoice))


class SalesOrderCreateInvoiceView(APIView):
    def post(self, request, order_id):
        order = get_object_or_404(
            SalesOrder.objects.prefetch_related("items"), id=order_id
        )
        delivery_note, error = _resolve_delivery_note(request, order)
        if error:
            return error
        invoice, created = _create_invoice(order, delivery_note)
        if not created:
            return _duplicate_invoice_response(invoice)

        invoice = get_object_or_404(_invoice_qs(), id=invoice.id)
        return Response(
            _invoice_detail_payload(invoice), status=status.HTTP_201_CREATED
        )


class DeliveryNoteCreateInvoiceView(APIView):
    def post(self, request, note_id):
        note = get_object_or_404(
            DeliveryNote.objects.select_related("sales_order", "quote").prefetch_related(
                "sales_order__items", "quote__items"
            ),
            id=note_id,
        )
        if note.sales_order is not None:
            order = note.sales_order
            invoice, created = _create_invoice(order, note)
        elif note.quote is not None:
            invoice, created = _create_invoice(None, note, quote=note.quote)
        else:
            return Response(
                {"detail": "Delivery note has no source document."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not created:
            return _duplicate_invoice_response(invoice)

        invoice = get_object_or_404(_invoice_qs(), id=invoice.id)
        return Response(
            _invoice_detail_payload(invoice), status=status.HTTP_201_CREATED
        )


class QuoteConvertToInvoiceView(APIView):
    """Free chain: create an invoice straight from a quote."""

    def post(self, request, quote_id):
        quote = get_object_or_404(
            Quote.objects.prefetch_related("items"), id=quote_id
        )
        invoice, created = _create_invoice(None, quote=quote)
        if not created:
            return _duplicate_invoice_response(invoice)

        invoice = get_object_or_404(_invoice_qs(), id=invoice.id)
        return Response(
            _invoice_detail_payload(invoice), status=status.HTTP_201_CREATED
        )


class InvoiceRevertView(APIView):
    """Free chain: delete an invoice (items cascade with it)."""

    def post(self, request, invoice_id):
        invoice = get_object_or_404(Invoice, id=invoice_id)
        invoice.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvoiceMarkPaidView(APIView):
    def post(self, request, invoice_id):
        invoice = get_object_or_404(Invoice, id=invoice_id)
        payment_method, error = _payment_value(
            request.data, "payment_method", invoice.payment_method, 50
        )
        if error:
            return error
        payment_reference, error = _payment_value(
            request.data, "payment_reference", invoice.payment_reference, 100
        )
        if error:
            return error

        updated = Invoice.objects.filter(
            id=invoice_id, status="unpaid"
        ).update(
            status="paid",
            paid_at=timezone.now(),
            payment_method=payment_method,
            payment_reference=payment_reference,
        )
        if not updated:
            return Response(
                {"detail": "Invoice is already paid."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invoice = get_object_or_404(_invoice_qs(), id=invoice_id)
        return Response(_invoice_detail_payload(invoice))


class InvoiceMarkUnpaidView(APIView):
    def post(self, request, invoice_id):
        updated = Invoice.objects.filter(
            id=invoice_id, status="paid"
        ).update(
            status="unpaid",
            paid_at=None,
            payment_method="",
            payment_reference="",
        )
        if not updated:
            return Response(
                {"detail": "Invoice is already unpaid."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invoice = get_object_or_404(_invoice_qs(), id=invoice_id)
        return Response(_invoice_detail_payload(invoice))


urlpatterns = [
    path(
        "api/invoices/",
        InvoiceListView.as_view(),
        name="api_invoice_list",
    ),
    path(
        "api/invoices/<int:invoice_id>/",
        InvoiceDetailView.as_view(),
        name="api_invoice_detail",
    ),
    path(
        "api/sales-orders/<int:order_id>/create-invoice/",
        SalesOrderCreateInvoiceView.as_view(),
        name="api_sales_order_create_invoice",
    ),
    path(
        "api/delivery-notes/<int:note_id>/create-invoice/",
        DeliveryNoteCreateInvoiceView.as_view(),
        name="api_delivery_note_create_invoice",
    ),
    path(
        "api/quotes/<int:quote_id>/convert-to-invoice/",
        QuoteConvertToInvoiceView.as_view(),
        name="api_quote_convert_to_invoice",
    ),
    path(
        "api/invoices/<int:invoice_id>/revert/",
        InvoiceRevertView.as_view(),
        name="api_invoice_revert",
    ),
    path(
        "api/invoices/<int:invoice_id>/mark-paid/",
        InvoiceMarkPaidView.as_view(),
        name="api_invoice_mark_paid",
    ),
    path(
        "api/invoices/<int:invoice_id>/mark-unpaid/",
        InvoiceMarkUnpaidView.as_view(),
        name="api_invoice_mark_unpaid",
    ),
]
