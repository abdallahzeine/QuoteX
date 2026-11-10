from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import page_envelope
from backend.payloads.quotes import quote_detail_payload
from backend.payloads.sales_orders import sales_order_detail_payload, sales_order_list_payload
from backend.services import quotes, sales_orders


class SalesOrderListView(APIView):
    def get(self, request):
        filters = {
            field: (request.query_params.get(field) or "").strip()
            for field in ("customer", "status", "date_from", "date_to")
        }
        page = sales_orders.list_sales_orders(page=request.query_params.get("page") or 1, **filters)
        return Response(page_envelope(page, sales_order_list_payload, **filters))


class SalesOrderDetailView(APIView):
    def get(self, request, order_id):
        return Response(sales_order_detail_payload(sales_orders.get_sales_order(order_id)))


class SalesOrderFulfillView(APIView):
    def post(self, request, order_id):
        order = sales_orders.set_sales_order_status(order_id, "fulfilled")
        return Response(sales_order_detail_payload(order))


class SalesOrderUnfulfillView(APIView):
    def post(self, request, order_id):
        order = sales_orders.set_sales_order_status(order_id, "confirmed")
        return Response(sales_order_detail_payload(order))


class QuoteAcceptView(APIView):
    def post(self, request, quote_id):
        return Response(quote_detail_payload(quotes.set_quote_status(quote_id, "accepted")))


class QuoteUnacceptView(APIView):
    def post(self, request, quote_id):
        return Response(quote_detail_payload(quotes.set_quote_status(quote_id, "active")))


class QuoteConvertToSalesOrderView(APIView):
    def post(self, request, quote_id):
        order = sales_orders.create_sales_order_from_quote(quote_id)
        return Response(sales_order_detail_payload(order), status=status.HTTP_201_CREATED)


class SalesOrderRevertToQuoteView(APIView):
    def post(self, request, order_id):
        return Response(quote_detail_payload(sales_orders.revert_sales_order(order_id)))


urlpatterns = [
    path(
        "api/sales-orders/",
        SalesOrderListView.as_view(),
        name="api_sales_order_list",
    ),
    path(
        "api/sales-orders/<int:order_id>/",
        SalesOrderDetailView.as_view(),
        name="api_sales_order_detail",
    ),
    path(
        "api/sales-orders/<int:order_id>/fulfill/",
        SalesOrderFulfillView.as_view(),
        name="api_sales_order_fulfill",
    ),
    path(
        "api/sales-orders/<int:order_id>/unfulfill/",
        SalesOrderUnfulfillView.as_view(),
        name="api_sales_order_unfulfill",
    ),
    path(
        "api/sales-orders/<int:order_id>/revert-to-quote/",
        SalesOrderRevertToQuoteView.as_view(),
        name="api_sales_order_revert_to_quote",
    ),
    path(
        "api/quotes/<int:quote_id>/accept/",
        QuoteAcceptView.as_view(),
        name="api_quote_accept",
    ),
    path(
        "api/quotes/<int:quote_id>/unaccept/",
        QuoteUnacceptView.as_view(),
        name="api_quote_unaccept",
    ),
    path(
        "api/quotes/<int:quote_id>/convert-to-sales-order/",
        QuoteConvertToSalesOrderView.as_view(),
        name="api_quote_convert_to_sales_order",
    ),
]
