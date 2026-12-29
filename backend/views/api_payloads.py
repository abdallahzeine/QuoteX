"""Shared serializers/helpers for JSON API payloads (quotes, customers, ...)."""

import re
from decimal import Decimal, InvalidOperation

from ..models import COMPANY_SNAPSHOT_FIELDS

PAGE_SIZE = 10
MAX_DB_INT = 9223372036854775807
_INT_RE = re.compile(r"^[+-]?\d+$")


def parse_strict_int(raw):
    """Parse an exact integer (rejecting booleans, floats, and non-digit strings)."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if _INT_RE.match(text):
            return int(text)
    return None


def _money(value):
    if value is None:
        return "0.00"
    try:
        d = Decimal(value)
        if not d.is_finite():
            return "0.00"
        return f"{d:.2f}"
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def _rate(value):
    if value is None:
        return "0.0000"
    try:
        d = Decimal(value)
        if not d.is_finite():
            return "0.0000"
        return f"{d:.4f}"
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def _customer_brief(customer):
    return {
        "id": customer.id,
        "name": customer.name,
        "phone": customer.phone or "",
    }


def _quote_customer_payload(quote):
    return {
        "id": quote.customer_profile_id,
        "name": quote.customer_name,
        "phone": quote.customer_phone,
    }


def _quote_company_payload(quote):
    snap = quote.company_snapshot
    if not snap:
        return None
    logo = (
        quote.company_profile.logo.url
        if quote.company_profile_id and quote.company_profile and quote.company_profile.logo
        else None
    )
    address_parts = [
        snap.get("building") or "",
        snap.get("street") or "",
        snap.get("area") or "",
        snap.get("city") or "",
        snap.get("post_code") or "",
        snap.get("country") or "",
    ]
    payload = {
        "id": quote.company_profile_id,
        "full_address": ", ".join(part for part in address_parts if part),
        "logo": logo,
    }
    for field in COMPANY_SNAPSHOT_FIELDS:
        payload[field] = snap.get(field) or ""
    return payload


def _quote_tax_payload(quote):
    if not quote.tax_profile_id:
        return None
    return {
        "id": quote.tax_profile_id,
        "name": quote.tax_name,
        "rate": _rate(quote.tax_rate),
        "percentage": float(quote.get_effective_tax_rate_percentage()),
    }


def _product_brief(product):
    return {
        "id": product.id,
        "name": product.name,
        "model_number": product.model_number or "",
        "manfacturer": product.manfacturer or "",
        "description": product.description,
        "cost_price": str(product.cost_price) if product.cost_price is not None else None,
        "selling_price": str(product.selling_price)
        if product.selling_price is not None
        else None,
        "price": str(product.selling_price) if product.selling_price is not None else "0.00",
    }
