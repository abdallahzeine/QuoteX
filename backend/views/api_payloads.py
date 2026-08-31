"""Shared serializers/helpers for JSON API payloads (quotes, sales orders, ...)."""

from decimal import Decimal, InvalidOperation

PAGE_SIZE = 10


def _money(value):
    if value is None:
        return "0.00"
    try:
        return str(Decimal(value).quantize(Decimal("0.01")))
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def _rate(value):
    if value is None:
        return "0.0000"
    try:
        return str(Decimal(value).quantize(Decimal("0.0001")))
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def _customer_brief(customer):
    return {
        "id": customer.id,
        "name": customer.name,
        "phone": customer.phone or "",
    }


def _company_brief(company):
    if not company:
        return None
    return {
        "id": company.id,
        "name": company.name,
        "email": company.email or "",
        "phone": company.phone or "",
        "tax_code": company.tax_code or "",
        "city": company.city or "",
        "full_address": company.get_full_address() or "",
    }


def _tax_brief(tax):
    if not tax:
        return None
    return {
        "id": tax.id,
        "name": tax.name,
        "rate": _rate(tax.rate),
        "percentage": float(tax.get_percentage()),
        "is_active": tax.is_active,
    }


def _product_brief(product):
    return {
        "id": product.id,
        "name": product.name,
        "model_number": product.model_number or "",
        "manfacturer": product.manfacturer or "",
        "cost_price": str(product.cost_price) if product.cost_price is not None else None,
        "selling_price": str(product.selling_price)
        if product.selling_price is not None
        else None,
        "price": str(product.selling_price) if product.selling_price is not None else "0.00",
    }
