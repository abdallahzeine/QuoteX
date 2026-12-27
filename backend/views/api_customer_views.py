from decimal import Decimal

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..forms import customer_form
from ..models import Coustomer, DeliveryNote, Quote
from .api_payloads import MAX_DB_INT, _money

PAGE_SIZE = 8

SORT_FIELDS = {
    "name": "name",
    "phone": "phone",
    "id": "id",
}


def _customer_payload(customer):
    return {
        "id": customer.id,
        "name": customer.name,
        "phone": customer.phone or "",
    }


def _form_errors(form):
    return {field: [str(e) for e in errors] for field, errors in form.errors.items()}


def _get_customer_or_404(customer_id):
    if customer_id <= 0 or customer_id > MAX_DB_INT:
        raise Http404
    return get_object_or_404(Coustomer, id=customer_id)


class CustomerListCreateView(APIView):
    """List (search + pagination) and create customers."""

    def get(self, request):
        qs = Coustomer.objects.all()
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(phone__icontains=search))
        ordering = (request.query_params.get("ordering") or "name").strip().lower()
        descending = ordering.startswith("-")
        key = ordering.lstrip("-")
        if key not in SORT_FIELDS:
            key = "name"
            descending = False
        qs = qs.order_by(("-" if descending else "") + SORT_FIELDS[key])
        paginator = Paginator(qs, PAGE_SIZE)
        page = paginator.get_page(request.query_params.get("page") or 1)
        return Response(
            {
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "page_size": PAGE_SIZE,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
                "results": [_customer_payload(c) for c in page],
            }
        )

    def post(self, request):
        form = customer_form(data=request.data)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        customer = form.save()
        return Response(_customer_payload(customer), status=status.HTTP_201_CREATED)


class CustomerDetailView(APIView):
    """Update or delete a customer."""

    def put(self, request, customer_id):
        customer = _get_customer_or_404(customer_id)
        form = customer_form(data=request.data, instance=customer)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        customer = form.save()
        return Response(_customer_payload(customer))

    def patch(self, request, customer_id):
        customer = _get_customer_or_404(customer_id)
        # Merge only provided fields over instance values so that required
        # fields omitted by the client keep their current values (PATCH semantics).
        data = {field: getattr(customer, field) for field in customer_form.Meta.fields}
        data.update(
            {k: v for k, v in request.data.items() if k in customer_form.Meta.fields}
        )
        form = customer_form(data=data, instance=customer)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        customer = form.save()
        return Response(_customer_payload(customer))

    def delete(self, request, customer_id):
        with transaction.atomic():
            customer = _get_customer_or_404(customer_id)
            if Quote.objects.filter(customer_profile=customer).exists():
                return Response(
                    {
                        "detail": (
                            f'Cannot delete customer "{customer.name}" '
                            "because they have associated quotes."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                customer.delete()
            except ProtectedError:
                return Response(
                    {
                        "detail": (
                            f'Cannot delete customer "{customer.name}" '
                            "because they have associated documents."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return Response(status=status.HTTP_204_NO_CONTENT)


def _customer_profile_payload(customer):
    """Customer profile: stats + related documents (one payload)."""
    quotes = list(
        customer.quotes.prefetch_related("items").order_by("-created_at")
    )
    delivery_notes = list(
        DeliveryNote.objects.filter(quote__customer_profile=customer).order_by(
            "-created_at"
        )
    )

    quote_total = sum((q.total() for q in quotes), Decimal("0.00"))
    delivered_dn = sum(1 for d in delivery_notes if d.status == "delivered")

    activity_dates = [
        d.created_at for d in (quotes + delivery_notes) if d.created_at
    ]
    first_activity = min(activity_dates).isoformat() if activity_dates else None
    last_activity = max(activity_dates).isoformat() if activity_dates else None

    return {
        "customer": _customer_payload(customer),
        "stats": {
            "total_documents": len(quotes) + len(delivery_notes),
            "quotes": {"count": len(quotes), "total": _money(quote_total)},
            "delivery_notes": {
                "count": len(delivery_notes),
                "delivered": delivered_dn,
            },
            "first_activity": first_activity,
            "last_activity": last_activity,
        },
        "documents": {
            "quotes": [
                {
                    "id": q.id,
                    "number": None,
                    "date": (q.quote_date or q.created_at).isoformat()
                    if (q.quote_date or q.created_at)
                    else None,
                    "status": q.status,
                    "total": _money(q.total()),
                }
                for q in quotes
            ],
            "delivery_notes": [
                {
                    "id": d.id,
                    "number": d.delivery_number,
                    "date": d.created_at.isoformat() if d.created_at else None,
                    "status": d.status,
                }
                for d in delivery_notes
            ],
        },
    }


class CustomerProfileView(APIView):
    """Aggregated profile: stats and related documents."""

    def get(self, request, customer_id):
        customer = _get_customer_or_404(customer_id)
        return Response(_customer_profile_payload(customer))


urlpatterns = [
    path("api/customers/", CustomerListCreateView.as_view(), name="api_customer_list"),
    path(
        "api/customers/<int:customer_id>/profile/",
        CustomerProfileView.as_view(),
        name="api_customer_profile",
    ),
    path(
        "api/customers/<int:customer_id>/",
        CustomerDetailView.as_view(),
        name="api_customer_detail",
    ),
]
