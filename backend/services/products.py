from collections.abc import Mapping
from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q

from backend.forms.product_forms import product_form
from backend.models import DeliveryNoteItem, InvoiceItem, Product, QuoteItem, SalesOrderItem

from ._common import form_errors, get_or_not_found, paginate
from .errors import RuleViolation, ValidationFailed


__all__ = (
    "list_products", "search_products", "list_manufacturers", "get_product",
    "create_product", "create_products", "update_product", "delete_product",
    "delete_products",
)

PAGE_SIZE = 10


@dataclass(frozen=True)
class BulkDeleteResult:
    deleted: int
    blocked: int


def list_products(search="", page=1):
    products = Product.objects.order_by("name")
    if search:
        products = products.filter(
            Q(name__icontains=search)
            | Q(manfacturer__icontains=search)
            | Q(model_number__icontains=search)
        )
    return paginate(products, page, PAGE_SIZE)


def search_products(search="", manufacturer="", limit=50):
    products = Product.objects.order_by("name")
    if search:
        products = products.filter(Q(name__icontains=search) | Q(model_number__icontains=search))
    if manufacturer:
        products = products.filter(manfacturer=manufacturer)
    return tuple(products[:limit])


def list_manufacturers():
    return list(
        Product.objects.exclude(manfacturer="")
        .order_by("manfacturer")
        .values_list("manfacturer", flat=True)
        .distinct()
    )


def get_product(product_id):
    return get_or_not_found(Product, id=product_id)


def _save_product(data, instance=None):
    form = product_form(data=data, instance=instance)
    if not form.is_valid():
        raise ValidationFailed(form_errors(form))
    return form.save()


@transaction.atomic
def create_product(data):
    return _save_product(data)


@transaction.atomic
def create_products(rows):
    if not isinstance(rows, list) or not rows:
        raise ValidationFailed({"products": ["Expected a non-empty list."]})
    forms = []
    errors = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            fields = {"__all__": ["Invalid product row."]}
        else:
            form = product_form(data=row)
            if form.is_valid():
                forms.append(form)
                continue
            fields = form_errors(form)
        errors.append({"index": index, "fields": fields})
    if errors:
        raise ValidationFailed({"errors": errors})
    return tuple(form.save() for form in forms)


@transaction.atomic
def update_product(product_id, data):
    return _save_product(data, get_product(product_id))


def _product_refs(model, product_ids):
    return model.objects.filter(product_id__in=product_ids).values_list("product_id", flat=True)


def _used_product_ids(product_ids):
    quote_refs = _product_refs(QuoteItem, product_ids)
    return set(quote_refs.union(
        _product_refs(SalesOrderItem, product_ids),
        _product_refs(DeliveryNoteItem, product_ids),
        _product_refs(InvoiceItem, product_ids),
    ))


@transaction.atomic
def delete_product(product_id):
    product = get_product(product_id)
    if _used_product_ids([product_id]):
        if _product_refs(QuoteItem, [product_id]).exists():
            raise RuleViolation(
                f'Cannot delete product "{product.name}" because it is used on one or more quotes.'
            )
        raise RuleViolation(
            f'Cannot delete product "{product.name}" because it is used on documents.'
        )
    product.delete()


@transaction.atomic
def delete_products(ids):
    # F3: permissive coercion and counting preserve the existing API behavior.
    try:
        product_ids = [int(product_id) for product_id in ids]
    except (TypeError, ValueError):
        raise RuleViolation("Invalid product ids.") from None
    if not product_ids:
        raise RuleViolation("No products selected for deletion.")
    in_use = _used_product_ids(product_ids)
    deletable = [product_id for product_id in product_ids if product_id not in in_use]
    if deletable:
        Product.objects.filter(id__in=deletable).delete()
    return BulkDeleteResult(deleted=len(deletable), blocked=len(product_ids) - len(deletable))
