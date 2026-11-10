from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import page_envelope
from backend.payloads.delivery_notes import delivery_note_detail_payload, delivery_note_list_payload
from backend.services import delivery_notes
from backend.services._common import require_mapping


class DeliveryNoteListView(APIView):
    def get(self, request):
        filters = {
            name: (request.query_params.get(name) or "").strip()
            for name in ("customer", "status", "date_from", "date_to")
        }
        page = delivery_notes.list_delivery_notes(
            **filters, page=request.query_params.get("page") or 1
        )
        return Response(page_envelope(page, delivery_note_list_payload, **filters))


class DeliveryNoteDetailView(APIView):
    def get(self, request, note_id):
        return Response(delivery_note_detail_payload(delivery_notes.get_delivery_note(note_id)))


class SalesOrderCreateDeliveryNoteView(APIView):
    def post(self, request, order_id):
        note = delivery_notes.create_delivery_note_from_sales_order(order_id)
        return Response(delivery_note_detail_payload(note), status=status.HTTP_201_CREATED)


class DeliveryNoteDeliverView(APIView):
    def post(self, request, note_id):
        body = require_mapping(request.data)
        note = delivery_notes.mark_delivered(note_id, body.get("received_by", ""))
        return Response(delivery_note_detail_payload(note))


class DeliveryNoteUndeliverView(APIView):
    def post(self, request, note_id):
        return Response(delivery_note_detail_payload(delivery_notes.mark_undelivered(note_id)))


class QuoteConvertToDeliveryNoteView(APIView):
    def post(self, request, quote_id):
        note = delivery_notes.create_delivery_note_from_quote(quote_id)
        return Response(delivery_note_detail_payload(note), status=status.HTTP_201_CREATED)


class DeliveryNoteRevertView(APIView):
    def post(self, request, note_id):
        delivery_notes.revert_delivery_note(note_id)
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
