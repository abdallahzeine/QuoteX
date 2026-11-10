from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import customer_brief, page_envelope, product_brief
from backend.payloads.quotes import (
    quote_detail_payload,
    quote_form_options_payload,
    quote_list_payload,
)
from backend.services import customers, products, quotes

# Temporary compatibility for the sales-order views until their extraction.
from backend.services.quotes import _quote_qs

_quote_detail_payload = quote_detail_payload


class QuoteListCreateView(APIView):
    def get(self, request):
        customer = (request.query_params.get("customer") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()
        page = quotes.list_quotes(customer, date_from, date_to, request.query_params.get("page") or 1)
        return Response(page_envelope(
            page, quote_list_payload, customer=customer, date_from=date_from, date_to=date_to
        ))

    def post(self, request):
        quote = quotes.create_quote(request.data)
        return Response(quote_detail_payload(quote), status=status.HTTP_201_CREATED)


class QuoteDetailView(APIView):
    def get(self, request, quote_id):
        return Response(quote_detail_payload(quotes.get_quote(quote_id)))

    def delete(self, request, quote_id):
        quotes.delete_quote(quote_id)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def put(self, request, quote_id):
        return Response(quote_detail_payload(quotes.update_quote(quote_id, request.data)))

    patch = put


class QuoteFormOptionsView(APIView):
    def get(self, request):
        return Response(quote_form_options_payload(quotes.quote_form_options()))


class QuoteCustomerSelectorView(APIView):
    def get(self, request):
        search = (request.query_params.get("search") or "").strip()
        results = customers.search_customers(search)
        return Response({"results": [customer_brief(customer) for customer in results]})


class QuoteProductSelectorView(APIView):
    def get(self, request):
        search = (request.query_params.get("search") or "").strip()
        manufacturer = (request.query_params.get("manufacturer") or "").strip()
        results = products.search_products(search, manufacturer)
        return Response({"results": [product_brief(product) for product in results]})


urlpatterns = [
    path("api/quotes/", QuoteListCreateView.as_view(), name="api_quote_list"),
    path(
        "api/quotes/form-options/",
        QuoteFormOptionsView.as_view(),
        name="api_quote_form_options",
    ),
    path(
        "api/quotes/selectors/customers/",
        QuoteCustomerSelectorView.as_view(),
        name="api_quote_customer_selector",
    ),
    path(
        "api/quotes/selectors/products/",
        QuoteProductSelectorView.as_view(),
        name="api_quote_product_selector",
    ),
    path(
        "api/quotes/<int:quote_id>/",
        QuoteDetailView.as_view(),
        name="api_quote_detail",
    ),
]
