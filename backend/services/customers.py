from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q

from backend.forms.customer_forms import customer_action_form, customer_form
from backend.models import Coustomer, CustomerAction, DeliveryNote

from ._common import form_errors, get_or_not_found, paginate, require_mapping, to_limit
from .errors import RuleViolation, ValidationFailed


__all__ = (
    "list_customers", "search_customers", "get_customer", "get_customer_profile",
    "create_customer", "update_customer", "delete_customer", "list_customer_actions",
    "create_customer_action", "update_customer_action", "delete_customer_action",
)

PAGE_SIZE = 8
SORT_FIELDS = {"name": "name", "phone": "phone", "id": "id"}


@dataclass(frozen=True)
class CustomerProfile:
    customer: Coustomer
    stats: dict
    documents: dict
    actions: tuple[CustomerAction, ...]


def _matching_customers(search):
    customers = Coustomer.objects.all()
    if search:
        customers = customers.filter(Q(name__icontains=search) | Q(phone__icontains=search))
    return customers


def list_customers(search="", ordering="name", page=1):
    ordering = ordering.strip().lower() if isinstance(ordering, str) else ""
    field = SORT_FIELDS.get(ordering.lstrip("-"))
    if field is None:
        order_by = "name"
    else:
        order_by = f"-{field}" if ordering.startswith("-") else field
    return paginate(_matching_customers(search).order_by(order_by), page, PAGE_SIZE)


def search_customers(search="", limit=50):
    return tuple(_matching_customers(search).order_by("name")[:to_limit(limit)])


def get_customer(customer_id):
    return get_or_not_found(Coustomer, id=customer_id)


def _validate(form):
    if not form.is_valid():
        raise ValidationFailed(form_errors(form))


def _merge_fields(form_class, instance, data, **current_values):
    values = {field: getattr(instance, field) for field in form_class.Meta.fields}
    values.update(current_values)
    values.update({field: value for field, value in data.items() if field in values})
    return values


@transaction.atomic
def create_customer(data):
    form = customer_form(data=require_mapping(data))
    _validate(form)
    return form.save()


@transaction.atomic
def update_customer(customer_id, data, partial=False):
    customer = get_customer(customer_id)
    data = require_mapping(data)
    if partial:
        data = _merge_fields(customer_form, customer, data)
    form = customer_form(data=data, instance=customer)
    _validate(form)
    return form.save()


@transaction.atomic
def delete_customer(customer_id):
    customer = get_customer(customer_id)
    if customer.quotes.exists():
        raise RuleViolation(f'Cannot delete customer "{customer.name}" because they have associated quotes.')
    if customer.sales_orders.exists() or customer.invoices.exists():
        raise RuleViolation(
            f'Cannot delete customer "{customer.name}" because they have associated sales orders or invoices.'
        )
    customer.delete()


def _ordered_documents(customer):
    return {
        "quotes": tuple(customer.quotes.select_related("tax_profile").prefetch_related("items").order_by("-created_at")),
        "sales_orders": tuple(customer.sales_orders.select_related("tax_profile").prefetch_related("items").order_by("-created_at")),
        "delivery_notes": tuple(
            DeliveryNote.objects.filter(
                Q(sales_order__customer_profile=customer) | Q(quote__customer_profile=customer)
            ).distinct().order_by("-created_at")
        ),
        "invoices": tuple(customer.invoices.select_related("tax_profile").prefetch_related("items").order_by("-created_at")),
    }


def _profile_stats(documents, actions):
    quotes = documents["quotes"]
    orders = documents["sales_orders"]
    notes = documents["delivery_notes"]
    invoices = documents["invoices"]
    outstanding = sum(invoice.total() for invoice in invoices if invoice.status == "unpaid")
    activity_dates = [
        document.created_at for group in documents.values() for document in group
        if document.created_at
    ]
    return {
        "total_documents": sum(len(group) for group in documents.values()),
        "quotes": {"count": len(quotes), "total": sum(quote.total() for quote in quotes)},
        "sales_orders": {"count": len(orders), "total": sum(order.total() for order in orders)},
        "delivery_notes": {
            "count": len(notes),
            "delivered": sum(note.status == "delivered" for note in notes),
        },
        "invoices": {
            "count": len(invoices),
            "total": sum(invoice.total() for invoice in invoices),
            "paid": sum(invoice.status == "paid" for invoice in invoices),
            "outstanding": outstanding,
        },
        "outstanding_balance": outstanding,
        "open_actions": sum(not action.done for action in actions),
        "first_activity": min(activity_dates, default=None),
        "last_activity": max(activity_dates, default=None),
    }


def get_customer_profile(customer_id):
    customer = get_customer(customer_id)
    documents = _ordered_documents(customer)
    actions = tuple(customer.actions.all())
    return CustomerProfile(customer, _profile_stats(documents, actions), documents, actions)


def list_customer_actions(customer_id):
    return tuple(get_customer(customer_id).actions.all())


@transaction.atomic
def create_customer_action(customer_id, data):
    customer = get_customer(customer_id)
    form = customer_action_form(data=require_mapping(data))
    _validate(form)
    action = form.save(commit=False)
    action.customer = customer
    action.save()
    return action


def _get_action(customer_id, action_id):
    return get_or_not_found(CustomerAction, customer_id=customer_id, id=action_id)


@transaction.atomic
def update_customer_action(customer_id, action_id, data):
    action = _get_action(customer_id, action_id)
    due_date = action.due_date.isoformat() if action.due_date is not None else None
    values = _merge_fields(
        customer_action_form, action, require_mapping(data), due_date=due_date
    )
    form = customer_action_form(data=values, instance=action)
    _validate(form)
    return form.save()


@transaction.atomic
def delete_customer_action(customer_id, action_id):
    _get_action(customer_id, action_id).delete()
