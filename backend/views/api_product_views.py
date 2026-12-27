from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..forms import product_form
from ..models import DeliveryNoteItem, Product, QuoteItem
from .api_payloads import MAX_DB_INT, parse_strict_int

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


def _get_product_or_404(product_id):
    if product_id <= 0 or product_id > MAX_DB_INT:
        raise Http404
    return get_object_or_404(Product, id=product_id)


class ProductListCreateView(APIView):
    def get(self, request):
        search = request.query_params.get("search", "").strip()
        qs = Product.objects.all().order_by("name")
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(description__icontains=search)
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
        product = _get_product_or_404(product_id)
        return Response(_product_payload(product))

    def put(self, request, product_id):
        return self._update(request, product_id)

    def patch(self, request, product_id):
        return self._update(request, product_id)

    def _update(self, request, product_id):
        product = _get_product_or_404(product_id)
        form = product_form(data=request.data, instance=product)
        if form.is_valid():
            product = form.save()
            return Response(_product_payload(product))
        return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, product_id):
        with transaction.atomic():
            product = _get_product_or_404(product_id)
            on_quotes = QuoteItem.objects.filter(product=product).exists()
            on_notes = DeliveryNoteItem.objects.filter(product=product).exists()
            if on_quotes or on_notes:
                if on_quotes and on_notes:
                    reason = "quotes and delivery notes"
                elif on_quotes:
                    reason = "one or more quotes"
                else:
                    reason = "one or more delivery notes"
                return Response(
                    {
                        "detail": (
                            f'Cannot delete product "{product.name}" because it is '
                            f"used on {reason}."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                product.delete()
            except ProtectedError:
                return Response(
                    {
                        "detail": (
                            f'Cannot delete product "{product.name}" because it is '
                            "referenced by existing documents."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductBulkDeleteView(APIView):
    def post(self, request):
        raw = request.data.get("ids")
        if raw is None:
            raw = request.data.get("selected_products")
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            return Response(
                {"detail": "Invalid product ids."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        product_ids = []
        for item in raw:
            pid = parse_strict_int(item)
            if pid is None:
                return Response(
                    {"detail": "Invalid product ids."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            product_ids.append(pid)
        if not product_ids:
            return Response(
                {"detail": "No products selected for deletion."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        queryable = list(dict.fromkeys(pid for pid in product_ids if 0 < pid <= MAX_DB_INT))
        with transaction.atomic():
            existing_ids = (
                set(Product.objects.filter(id__in=queryable).values_list("id", flat=True))
                if queryable
                else set()
            )
            in_use_quotes = (
                set(
                    QuoteItem.objects.filter(product_id__in=existing_ids).values_list(
                        "product_id", flat=True
                    )
                )
                if existing_ids
                else set()
            )
            in_use_notes = (
                set(
                    DeliveryNoteItem.objects.filter(
                        product_id__in=existing_ids
                    ).values_list("product_id", flat=True)
                )
                if existing_ids
                else set()
            )
            in_use = in_use_quotes | in_use_notes
            deletable = existing_ids - in_use
            if not deletable and in_use:
                return Response(
                    {
                        "detail": (
                            "Cannot delete selected product(s) because they are "
                            "used on quotes or delivery notes."
                        ),
                        "deleted": 0,
                        "blocked": len(in_use),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            deleted_count = 0
            if deletable:
                _, per_model = Product.objects.filter(id__in=deletable).delete()
                deleted_count = per_model.get(Product._meta.label, 0)
        return Response(
            {
                "deleted": deleted_count,
                "blocked": len(in_use),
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
