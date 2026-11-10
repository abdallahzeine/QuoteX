from django.db import transaction
from django.db.models import Q

from backend.forms.tax_forms import tax_form
from backend.models import Tax

from ._common import form_errors, get_or_not_found, paginate
from .errors import RuleViolation, ValidationFailed


__all__ = (
    "list_taxes", "get_tax", "create_tax", "update_tax", "set_tax_active",
    "delete_tax",
)

PAGE_SIZE = 10


def list_taxes(search="", page=1):
    taxes = Tax.objects.order_by("-is_active", "name")
    if search:
        taxes = taxes.filter(Q(name__icontains=search) | Q(description__icontains=search))
    return paginate(taxes, page, PAGE_SIZE)


def get_tax(tax_id):
    return get_or_not_found(Tax, id=tax_id)


def _save_tax(data, instance=None):
    # F9: dict(QueryDict) produces lists, and an omitted checkbox becomes false.
    values = dict(data)
    values.setdefault("is_active", False)
    form = tax_form(values, instance=instance)
    if not form.is_valid():
        raise ValidationFailed(form_errors(form))
    return form.save()


@transaction.atomic
def create_tax(data):
    return _save_tax(data)


@transaction.atomic
def update_tax(tax_id, data):
    return _save_tax(data, get_tax(tax_id))


@transaction.atomic
def set_tax_active(tax_id, active=None):
    tax = get_tax(tax_id)
    tax.is_active = not tax.is_active if active is None else active
    tax.save(update_fields=["is_active", "updated_at"])
    return tax


@transaction.atomic
def delete_tax(tax_id):
    tax = get_tax(tax_id)
    if tax.quotes.exists():
        raise RuleViolation(f'Cannot delete tax profile "{tax.name}" because it is used on quotes.')
    tax.delete()
