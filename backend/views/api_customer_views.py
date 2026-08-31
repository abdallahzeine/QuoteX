from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..froms import customer_action_form, customer_form
from ..models import Coustomer, CustomerAction, DeliveryNote, Quote
from .api_payloads import _money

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

    def _get_customer(self, customer_id):
        return get_object_or_404(Coustomer, id=customer_id)

    def put(self, request, customer_id):
        customer = self._get_customer(customer_id)
        form = customer_form(data=request.data, instance=customer)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        customer = form.save()
        return Response(_customer_payload(customer))

    def patch(self, request, customer_id):
        customer = self._get_customer(customer_id)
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
        customer = self._get_customer(customer_id)
        customer = get_object_or_404(Coustomer, id=customer_id)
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
        customer.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _customer_action_payload(action):
    return {
        "id": action.id,
        "title": action.title,
        "note": action.note or "",
        "done": action.done,
        "due_date": action.due_date.isoformat() if action.due_date else None,
        "created_at": action.created_at.isoformat() if action.created_at else None,
        "updated_at": action.updated_at.isoformat() if action.updated_at else None,
    }


def _customer_profile_payload(customer):
    """Customer profile: stats + related documents + actions (one payload)."""
    quotes = list(
        customer.quotes.select_related("customer_profile")
        .prefetch_related("items")
        .order_by("-created_at")
    )
    sales_orders = list(
        customer.sales_orders.prefetch_related("items").order_by("-created_at")
    )
    delivery_notes = list(
        DeliveryNote.objects.filter(
            Q(sales_order__customer_profile=customer)
            | Q(quote__customer_profile=customer)
        )
        .distinct()
        .order_by("-created_at")
    )
    invoices = list(customer.invoices.prefetch_related("items").order_by("-created_at"))

    quote_total = sum(q.total() for q in quotes)
    so_total = sum(o.total() for o in sales_orders)
    inv_total = sum(i.total() for i in invoices)
    outstanding = sum(i.total() for i in invoices if i.status == "unpaid")
    paid_count = sum(1 for i in invoices if i.status == "paid")
    delivered_dn = sum(1 for d in delivery_notes if d.status == "delivered")

    activity_dates = [
        d.created_at
        for d in (quotes + sales_orders + delivery_notes + invoices)
        if d.created_at
    ]
    first_activity = min(activity_dates).isoformat() if activity_dates else None
    last_activity = max(activity_dates).isoformat() if activity_dates else None

    actions = list(customer.actions.all())

    return {
        "customer": _customer_payload(customer),
        "stats": {
            "total_documents": len(quotes) + len(sales_orders) + len(delivery_notes) + len(invoices),
            "quotes": {"count": len(quotes), "total": _money(quote_total)},
            "sales_orders": {"count": len(sales_orders), "total": _money(so_total)},
            "delivery_notes": {
                "count": len(delivery_notes),
                "delivered": delivered_dn,
            },
            "invoices": {
                "count": len(invoices),
                "total": _money(inv_total),
                "paid": paid_count,
                "outstanding": _money(outstanding),
            },
            "outstanding_balance": _money(outstanding),
            "open_actions": sum(1 for a in actions if not a.done),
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
            "sales_orders": [
                {
                    "id": o.id,
                    "number": o.order_number,
                    "date": o.created_at.isoformat() if o.created_at else None,
                    "status": o.status,
                    "total": _money(o.total()),
                }
                for o in sales_orders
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
            "invoices": [
                {
                    "id": i.id,
                    "number": i.invoice_number,
                    "date": i.created_at.isoformat() if i.created_at else None,
                    "status": i.status,
                    "total": _money(i.total()),
                    "paid_at": i.paid_at.isoformat() if i.paid_at else None,
                }
                for i in invoices
            ],
        },
        "actions": [_customer_action_payload(a) for a in actions],
    }


class CustomerProfileView(APIView):
    """Aggregated profile: stats, related documents, and follow-up actions."""

    def get(self, request, customer_id):
        customer = get_object_or_404(Coustomer, id=customer_id)
        return Response(_customer_profile_payload(customer))


class CustomerActionListCreateView(APIView):
    """List and create follow-up actions for a customer."""

    def get(self, request, customer_id):
        customer = get_object_or_404(Coustomer, id=customer_id)
        actions = list(customer.actions.all())
        return Response({"results": [_customer_action_payload(a) for a in actions]})

    def post(self, request, customer_id):
        customer = get_object_or_404(Coustomer, id=customer_id)
        form = customer_action_form(data=request.data)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        action = form.save(commit=False)
        action.customer = customer
        action.save()
        return Response(
            _customer_action_payload(action), status=status.HTTP_201_CREATED
        )


class CustomerActionDetailView(APIView):
    """Update (PATCH semantics) or delete a single customer action."""

    def _get_action(self, customer_id, action_id):
        return get_object_or_404(
            CustomerAction, customer_id=customer_id, id=action_id
        )

    def patch(self, request, customer_id, action_id):
        action = self._get_action(customer_id, action_id)
        # Merge provided fields over current values (PATCH semantics).
        data = {}
        for field in customer_action_form.Meta.fields:
            value = getattr(action, field)
            if field == "due_date" and value is not None:
                value = value.isoformat()
            data[field] = value
        data.update(
            {
                k: v
                for k, v in request.data.items()
                if k in customer_action_form.Meta.fields
            }
        )
        form = customer_action_form(data=data, instance=action)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        action = form.save()
        return Response(_customer_action_payload(action))

    def delete(self, request, customer_id, action_id):
        action = self._get_action(customer_id, action_id)
        action.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# Module list only — not wired into backend/urls.py yet.
urlpatterns = [
    path("api/customers/", CustomerListCreateView.as_view(), name="api_customer_list"),
    path(
        "api/customers/<int:customer_id>/profile/",
        CustomerProfileView.as_view(),
        name="api_customer_profile",
    ),
    path(
        "api/customers/<int:customer_id>/actions/",
        CustomerActionListCreateView.as_view(),
        name="api_customer_actions",
    ),
    path(
        "api/customers/<int:customer_id>/actions/<int:action_id>/",
        CustomerActionDetailView.as_view(),
        name="api_customer_action_detail",
    ),
    path(
        "api/customers/<int:customer_id>/",
        CustomerDetailView.as_view(),
        name="api_customer_detail",
    ),
]
