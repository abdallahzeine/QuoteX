from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import page_envelope
from backend.payloads.invoices import invoice_detail_payload, invoice_list_payload
from backend.services import invoices
from backend.services._common import require_mapping


class InvoiceListView(APIView):
    def get(self, request):
        filters = {
            name: (request.query_params.get(name) or "").strip()
            for name in ("customer", "status", "date_from", "date_to")
        }
        page = invoices.list_invoices(**filters, page=request.query_params.get("page") or 1)
        return Response(page_envelope(page, invoice_list_payload, **filters))


class InvoiceDetailView(APIView):
    def get(self, request, invoice_id):
        return Response(invoice_detail_payload(invoices.get_invoice(invoice_id)))


class SalesOrderCreateInvoiceView(APIView):
    def post(self, request, order_id):
        body = require_mapping(request.data)
        invoice = invoices.create_invoice_from_sales_order(
            order_id, delivery_note_id=body.get("delivery_note")
        )
        return Response(invoice_detail_payload(invoice), status=status.HTTP_201_CREATED)


class DeliveryNoteCreateInvoiceView(APIView):
    def post(self, request, note_id):
        invoice = invoices.create_invoice_from_delivery_note(note_id)
        return Response(invoice_detail_payload(invoice), status=status.HTTP_201_CREATED)


class QuoteConvertToInvoiceView(APIView):
    def post(self, request, quote_id):
        invoice = invoices.create_invoice_from_quote(quote_id)
        return Response(invoice_detail_payload(invoice), status=status.HTTP_201_CREATED)


class InvoiceRevertView(APIView):
    def post(self, request, invoice_id):
        invoices.revert_invoice(invoice_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvoiceMarkPaidView(APIView):
    def post(self, request, invoice_id):
        body = require_mapping(request.data)
        # The HTTP API treats explicit null as a request to clear the field.
        payment_fields = {
            name: "" if value is None else value
            for name, value in body.items()
            if name in {"payment_method", "payment_reference"}
        }
        invoice = invoices.mark_invoice_paid(invoice_id, **payment_fields)
        return Response(invoice_detail_payload(invoice))


class InvoiceMarkUnpaidView(APIView):
    def post(self, request, invoice_id):
        return Response(invoice_detail_payload(invoices.mark_invoice_unpaid(invoice_id)))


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
