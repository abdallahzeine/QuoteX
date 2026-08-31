from datetime import datetime

from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import DocumentCounter, Quote, SalesOrder, SalesOrderItem
from .api_payloads import (
    PAGE_SIZE,
    _company_brief,
    _customer_brief,
    _money,
    _rate,
    _tax_brief,
)
from .api_quote_views import _quote_detail_payload, _quote_qs


def _so_product_brief(product):
    return {
        "id": product.id,
        "name": product.name,
        "model_number": product.model_number or "",
        "manfacturer": product.manfacturer or "",
    }


def _sales_order_item_payload(item):
    return {
        "id": item.id,
        "product": _so_product_brief(item.product),
        "unit_price": str(item.unit_price),
        "quantity": item.quantity,
        "total_price": str(item.total_price),
    }


def _sales_order_list_payload(order):
    return {
        "id": order.id,
        "order_number": order.order_number,
        "quote": {"id": order.quote_id},
        "customer": _customer_brief(order.customer_profile),
        "status": order.status,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "total": _money(order.total()),
    }


def _invoice_brief(order):
    invoice = getattr(order, "invoice", None)
    if invoice is None:
        return None
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "status": invoice.status,
    }


def _sales_order_detail_payload(order):
    items = list(order.items.select_related("product").all())
    return {
        "id": order.id,
        "order_number": order.order_number,
        "quote": {
            "id": order.quote_id,
            "quote_date": order.quote.quote_date.isoformat()
            if order.quote.quote_date
            else None,
        },
        "customer": _customer_brief(order.customer_profile),
        "company": _company_brief(order.company_profile),
        "tax_profile": _tax_brief(order.tax_profile),
        "tax_rate": _rate(order.tax_rate),
        "effective_tax_rate": _rate(order.get_effective_tax_rate()),
        "effective_tax_rate_percentage": float(
            order.get_effective_tax_rate_percentage()
        ),
        "tax_display_name": order.get_tax_display_name(),
        "status": order.status,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "items": [_sales_order_item_payload(i) for i in items],
        "delivery_notes": [
            {"id": dn.id, "delivery_number": dn.delivery_number, "status": dn.status}
            for dn in order.delivery_notes.all()
        ],
        "invoice": _invoice_brief(order),
        "subtotal": _money(order.subtotal()),
        "tax_amount": _money(order.tax_amount()),
        "total": _money(order.total()),
    }


def _so_qs():
    return SalesOrder.objects.select_related(
        "customer_profile", "company_profile", "tax_profile", "quote", "invoice"
    ).prefetch_related("items__product", "delivery_notes")


class SalesOrderListView(APIView):
    def get(self, request):
        qs = SalesOrder.objects.select_related(
            "customer_profile", "tax_profile"
        ).prefetch_related("items")
        customer = (request.query_params.get("customer") or "").strip()
        order_status = (request.query_params.get("status") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()

        if customer:
            qs = qs.filter(customer_profile__name__icontains=customer)
        if order_status:
            qs = qs.filter(status=order_status)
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
                "results": [_sales_order_list_payload(o) for o in page],
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "page_size": PAGE_SIZE,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
                "customer": customer,
                "status": order_status,
                "date_from": date_from,
                "date_to": date_to,
            }
        )

    # No POST: conversion from an accepted quote is the only creation path.


class SalesOrderDetailView(APIView):
    def get(self, request, order_id):
        order = get_object_or_404(_so_qs(), id=order_id)
        return Response(_sales_order_detail_payload(order))

    # No PUT/PATCH/DELETE: price lock. DRF returns 405 for undefined methods.


class SalesOrderFulfillView(APIView):
    def post(self, request, order_id):
        updated = SalesOrder.objects.filter(
            id=order_id, status="confirmed"
        ).update(status="fulfilled")
        if not updated:
            return Response(
                {"detail": "Sales order is already fulfilled."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        order = get_object_or_404(_so_qs(), id=order_id)
        return Response(_sales_order_detail_payload(order))


class SalesOrderUnfulfillView(APIView):
    def post(self, request, order_id):
        updated = SalesOrder.objects.filter(
            id=order_id, status="fulfilled"
        ).update(status="confirmed")
        if not updated:
            return Response(
                {"detail": "Sales order is already confirmed."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        order = get_object_or_404(_so_qs(), id=order_id)
        return Response(_sales_order_detail_payload(order))


class QuoteAcceptView(APIView):
    def post(self, request, quote_id):
        quote = get_object_or_404(Quote, id=quote_id)
        if quote.status != "accepted":
            quote.status = "accepted"
            quote.save(update_fields=["status"])
        quote = get_object_or_404(_quote_qs(), id=quote.id)
        return Response(_quote_detail_payload(quote))


class QuoteUnacceptView(APIView):
    def post(self, request, quote_id):
        quote = get_object_or_404(Quote, id=quote_id)
        if quote.status != "active":
            quote.status = "active"
            quote.save(update_fields=["status"])
        quote = get_object_or_404(_quote_qs(), id=quote.id)
        return Response(_quote_detail_payload(quote))


class QuoteConvertToSalesOrderView(APIView):
    def post(self, request, quote_id):
        quote = get_object_or_404(
            Quote.objects.prefetch_related("items"), id=quote_id
        )
        # Free chain: conversion no longer requires the quote to be accepted.
        with transaction.atomic():
            existing = getattr(quote, "sales_order", None)
            if existing is not None:
                return Response(
                    {
                        "detail": "Quote already converted to a sales order.",
                        "sales_order": existing.id,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            order = SalesOrder.objects.create(
                order_number=DocumentCounter.next_number("SO"),
                quote=quote,
                company_profile=quote.company_profile,
                customer_profile=quote.customer_profile,
                tax_profile=quote.tax_profile,
                tax_rate=quote.tax_rate,
            )
            SalesOrderItem.objects.bulk_create(
                [
                    SalesOrderItem(
                        sales_order=order,
                        product=item.product,
                        unit_price=item.unit_price,
                        cost_price=item.cost_price,
                        quantity=item.quantity,
                        total_price=item.total_price,
                    )
                    for item in quote.items.all()
                ]
            )

        order = get_object_or_404(_so_qs(), id=order.id)
        return Response(
            _sales_order_detail_payload(order), status=status.HTTP_201_CREATED
        )


class SalesOrderRevertToQuoteView(APIView):
    """Free chain: move a sales order back to its quote.

    All downstream documents (invoice, delivery notes) are deleted with it.
    """

    def post(self, request, order_id):
        order = get_object_or_404(
            SalesOrder.objects.select_related("quote").prefetch_related(
                "delivery_notes", "invoice"
            ),
            id=order_id,
        )
        quote = order.quote
        with transaction.atomic():
            invoice = getattr(order, "invoice", None)
            if invoice is not None:
                invoice.delete()
            for note in order.delivery_notes.all():
                for inv in note.invoices.all():
                    inv.delete()
                note.delete()
            order.delete()
        quote = get_object_or_404(_quote_qs(), id=quote.id)
        return Response(_quote_detail_payload(quote))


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
