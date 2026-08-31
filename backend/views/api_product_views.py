from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..froms import product_form
from ..models import Product, QuoteItem

PAGE_SIZE = 10


def _product_payload(product):
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "product_type": product.product_type,
        "manfacturer": product.manfacturer,
        "model_number": product.model_number,
        "cost_price": str(product.cost_price),
        "selling_price": str(product.selling_price),
        "profit_margin": float(product.profit_margin),
        "profit_amount": str(product.profit_amount),
    }


def _form_errors(form):
    return {field: [str(e) for e in errs] for field, errs in form.errors.items()}


class ProductListCreateView(APIView):
    def get(self, request):
        search = request.query_params.get("search", "").strip()
        qs = Product.objects.all().order_by("name")
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(manfacturer__icontains=search)
                | Q(model_number__icontains=search)
            )
        paginator = Paginator(qs, PAGE_SIZE)
        page_num = request.query_params.get("page") or 1
        page = paginator.get_page(page_num)
        return Response(
            {
                "results": [_product_payload(p) for p in page],
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "page_size": PAGE_SIZE,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
                "search": search,
            }
        )

    def post(self, request):
        form = product_form(data=request.data)
        if form.is_valid():
            product = form.save()
            return Response(_product_payload(product), status=status.HTTP_201_CREATED)
        return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)


class ProductDetailView(APIView):
    def get(self, request, product_id):
        product = get_object_or_404(Product, id=product_id)
        return Response(_product_payload(product))

    def put(self, request, product_id):
        return self._update(request, product_id)

    def patch(self, request, product_id):
        return self._update(request, product_id)

    def _update(self, request, product_id):
        product = get_object_or_404(Product, id=product_id)
        form = product_form(data=request.data, instance=product)
        if form.is_valid():
            product = form.save()
            return Response(_product_payload(product))
        return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, product_id):
        product = get_object_or_404(Product, id=product_id)
        if QuoteItem.objects.filter(product=product).exists():
            return Response(
                {
                    "detail": (
                        f'Cannot delete product "{product.name}" because it is '
                        "used on one or more quotes."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        product.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductBulkDeleteView(APIView):
    def post(self, request):
        raw = request.data.get("ids") or request.data.get("selected_products") or []
        try:
            product_ids = [int(x) for x in raw]
        except (TypeError, ValueError):
            return Response(
                {"detail": "Invalid product ids."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not product_ids:
            return Response(
                {"detail": "No products selected for deletion."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        in_use = set(
            QuoteItem.objects.filter(product_id__in=product_ids).values_list(
                "product_id", flat=True
            )
        )
        deletable = [pid for pid in product_ids if pid not in in_use]
        blocked = len(product_ids) - len(deletable)
        if deletable:
            Product.objects.filter(id__in=deletable).delete()
        return Response(
            {
                "deleted": len(deletable),
                "blocked": blocked,
            }
        )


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
