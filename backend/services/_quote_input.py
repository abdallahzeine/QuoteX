from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError

from backend.models import Company, Coustomer, Product, QuoteItem, Tax

from ._common import to_money, to_positive_int
from .errors import ValidationFailed


@dataclass(frozen=True)
class QuoteItemInput:
    product: Product
    unit_price: Decimal
    cost_price: Decimal
    quantity: int
    total_price: Decimal


@dataclass(frozen=True)
class QuoteInput:
    customer: Coustomer
    company: Company | None
    tax_profile: Tax | None
    tax_rate: Decimal
    items: tuple[QuoteItemInput, ...]


def parse(data):
    customer = _resolve_customer(data)
    company = _resolve_company(data)
    tax = _resolve_tax(data)
    return QuoteInput(
        customer=customer,
        company=company,
        tax_profile=tax,
        tax_rate=tax.rate if tax else Decimal("0.00"),
        items=_parse_items(data.get("items") or []),
    )


def _resolve_customer(data):
    customer_id = data.get("customer") or data.get("customer_profile")
    if not customer_id:
        raise ValidationFailed({"customer": ["Please select a customer."]})
    try:
        return Coustomer.objects.get(id=customer_id)
    except (Coustomer.DoesNotExist, ValueError, TypeError):
        raise ValidationFailed({"customer": ["Selected customer not found."]}) from None


def _resolve_company(data):
    company_id = data.get("company_profile")
    if not company_id:
        return None
    try:
        return Company.objects.get(id=company_id, is_active=True)
    except (Company.DoesNotExist, ValueError, TypeError):
        raise ValidationFailed(
            {"company_profile": ["Selected company not found or inactive."]}
        ) from None


def _resolve_tax(data):
    tax_profile_id = data.get("tax_profile")
    if not tax_profile_id:
        return None
    try:
        return Tax.objects.get(id=tax_profile_id, is_active=True)
    except (Tax.DoesNotExist, ValueError, TypeError):
        raise ValidationFailed(
            {"tax_profile": ["Selected tax profile not found or inactive."]}
        ) from None


def _parse_items(raw_items):
    if not isinstance(raw_items, list):
        raise ValidationFailed({"items": ["Items must be a list."]})
    items = []
    for index, raw in enumerate(raw_items, start=1):
        item = _parse_item(raw, index)
        if item is not None:
            items.append(item)
    if not items:
        raise ValidationFailed({"items": ["Please add at least one complete item to the quote."]})
    return tuple(items)


def _item_error(index, message):
    return ValidationFailed({"items": [f"Item {index}: {message}"]})


def _parse_item(raw, index):
    if not isinstance(raw, dict):
        raise _item_error(index, "invalid payload.")
    product_id = raw.get("product")
    unit_price_raw = raw.get("unit_price")
    quantity_raw = raw.get("quantity")
    if all(value in (None, "") for value in (product_id, unit_price_raw, quantity_raw)):
        return None
    if product_id in (None, ""):
        raise _item_error(index, "Please select a product.")
    if unit_price_raw in (None, ""):
        raise _item_error(index, "Please enter a unit price.")
    if quantity_raw in (None, ""):
        raise _item_error(index, "Please enter a quantity.")
    cost_price_raw = raw.get("cost_price")
    try:
        product = Product.objects.get(id=product_id)
        unit_price = Decimal(str(unit_price_raw))
        cost_price = (
            product.cost_price or Decimal("0")
            if cost_price_raw in (None, "")
            else Decimal(str(cost_price_raw))
        )
    except (Product.DoesNotExist, InvalidOperation, ValueError, TypeError):
        raise _item_error(index, "product or prices are invalid.") from None
    quantity = _parse_quantity(quantity_raw, index)
    unit_price = _round_price(unit_price, "unit_price", index)
    cost_price = _round_price(cost_price, "cost_price", index)
    total_price = _round_price(unit_price * quantity, "total_price", index)
    return QuoteItemInput(product, unit_price, cost_price, quantity, total_price)


def _round_price(amount, field, index):
    if amount.is_finite() and amount < 0:
        label = field.replace("_", " ").capitalize()
        raise _item_error(index, f"{label} cannot be negative.")
    try:
        rounded = to_money(amount, field)
        QuoteItem._meta.get_field(field).run_validators(rounded)
    except (ValidationFailed, ValidationError):
        raise _item_error(index, "product or prices are invalid.") from None
    return rounded


def _parse_quantity(raw, index):
    try:
        quantity = to_positive_int(raw, "quantity")
    except ValidationFailed:
        # Keep the established messages for inputs already rejected before F5.
        try:
            legacy_value = int(raw)
        except (TypeError, ValueError, OverflowError):
            message = "product or prices are invalid."
        else:
            message = "Quantity must be a positive integer."
            if legacy_value <= 0:
                message = "Quantity must be greater than zero."
        raise _item_error(index, message) from None
    try:
        QuoteItem._meta.get_field("quantity").run_validators(quantity)
    except ValidationError:
        raise _item_error(index, "Quantity is too large.") from None
    return quantity
