from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import page_envelope
from backend.payloads.products import bulk_delete_payload, product_payload
from backend.services import products
from backend.services._common import require_mapping


class ProductListCreateView(APIView):
    def get(self, request):
        search = request.query_params.get("search", "").strip()
        page = request.query_params.get("page") or 1
        results = products.list_products(search=search, page=page)
        return Response(page_envelope(results, product_payload, search=search))

    def post(self, request):
        product = products.create_product(request.data)
        return Response(product_payload(product), status=status.HTTP_201_CREATED)


class ProductDetailView(APIView):
    def get(self, request, product_id):
        return Response(product_payload(products.get_product(product_id)))

    def put(self, request, product_id):
        product = products.update_product(product_id, request.data)
        return Response(product_payload(product))

    patch = put

    def delete(self, request, product_id):
        products.delete_product(product_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductBulkDeleteView(APIView):
    def post(self, request):
        body = require_mapping(request.data)
        product_ids = body.get("ids") or body.get("selected_products") or []
        return Response(bulk_delete_payload(products.delete_products(product_ids)))


urlpatterns = [
    path("api/products/", ProductListCreateView.as_view(), name="api_product_list"),
    path(
        "api/products/bulk-delete/",
        ProductBulkDeleteView.as_view(),
        name="api_product_bulk_delete",
    ),
    path(
        "api/products/<int:product_id>/",
        ProductDetailView.as_view(),
        name="api_product_detail",
    ),
]
