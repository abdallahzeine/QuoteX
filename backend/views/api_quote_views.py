from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import (
    Company,
    Coustomer,
    Product,
    Quote,
    QuoteItem,
    Tax,
    company_snapshot_dict,
    discount_for,
    discount_shares,
    product_snapshot_dict,
)
from .api_payloads import (
    MAX_DB_INT,
    PAGE_SIZE,
    _customer_brief,
    _money,
    _product_brief,
    _quote_company_payload,
    _quote_customer_payload,
    _quote_tax_payload,
    _rate,
    parse_strict_int,
)

MAX_MONEY = Decimal("99999999.99")
MAX_QUANTITY = 2147483647


def _item_payload(item, discount):
    """`discount` is this line's part of the quote's discount."""
    cost = item.item_cost_total
    profit = item.item_profit - discount
    return {
        "id": item.id,
        "product": {
            "id": item.product_id,
            "name": item.product_name,
            "model_number": item.product_model_number,
            "manfacturer": item.product_manufacturer,
            "description": item.product_description,
            "cost_price": str(item.cost_price),
            "selling_price": str(item.unit_price),
            "price": str(item.unit_price),
        },
        "unit_price": str(item.unit_price),
        "cost_price": str(item.cost_price),
        "quantity": item.quantity,
        "total_price": str(item.total_price),
        "item_cost_total": _money(cost),
        "item_profit": _money(profit),
        "item_profit_margin": float(profit / cost * 100) if cost > 0 else 0.0,
    }


def _quote_list_payload(quote):
    return {
        "id": quote.id,
        "customer": _quote_customer_payload(quote),
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "created_at": quote.created_at.isoformat() if quote.created_at else None,
        "total": _money(quote.total()),
        "status": quote.status,
        "locked": bool(quote.delivery_notes.all()),
    }


def _quote_delivery_note_brief(note):
    return {"id": note.id, "delivery_number": note.delivery_number, "status": note.status}


def _quote_detail_payload(quote):
    items = list(quote.items.all())
    shares = discount_shares(quote.discount_amount, [i.total_price for i in items])
    return {
        "id": quote.id,
        "customer": _quote_customer_payload(quote),
        "company": _quote_company_payload(quote),
        "tax_profile": _quote_tax_payload(quote),
        "status": quote.status,
        "delivery_notes": [
            _quote_delivery_note_brief(n) for n in quote.delivery_notes.all()
        ],
        "tax_rate": _rate(quote.tax_rate),
        "effective_tax_rate": _rate(quote.get_effective_tax_rate()),
        "effective_tax_rate_percentage": float(
            quote.get_effective_tax_rate_percentage()
        ),
        "tax_display_name": quote.get_tax_display_name(),
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "created_at": quote.created_at.isoformat() if quote.created_at else None,
        "updated_at": quote.updated_at.isoformat() if quote.updated_at else None,
        "items": [_item_payload(*line) for line in zip(items, shares)],
        "subtotal": _money(quote.subtotal()),
        "discount_type": quote.discount_type,
        "discount_value": _money(quote.discount_value),
        "discount_amount": _money(quote.discount_amount),
        "net_subtotal": _money(quote.net_subtotal()),
        "tax_amount": _money(quote.tax_amount()),
        "total": _money(quote.total()),
        "total_cost": _money(quote.total_cost()),
        "total_profit": _money(quote.total_profit()),
        "profit_margin_percentage": float(quote.profit_margin_percentage()),
    }


def _quote_qs():
    return Quote.objects.select_related("company_profile").prefetch_related(
        "items", "delivery_notes"
    )


def _get_quote_or_404(qs, quote_id):
    if quote_id <= 0 or quote_id > MAX_DB_INT:
        raise Http404
    return get_object_or_404(qs, id=quote_id)


def _parse_money(raw, name, maximum=MAX_MONEY):
    """A typed amount with up to 2 decimals. Returns (value, message)."""
    if isinstance(raw, bool):
        return None, f"{name} must be a valid number."
    try:
        value = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None, f"{name} must be a valid number."
    if not value.is_finite():
        return None, f"{name} must be a finite number."
    if value < 0:
        return None, f"{name} cannot be negative."
    exp = value.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        return None, f"{name} cannot have more than 2 decimal places."
    if value > maximum:
        return None, f"{name} cannot exceed {maximum:,}."
    return value.quantize(Decimal("0.01")), None


def _resolve_discount(data, items):
    """The quote's discount fields, checked against its lines.
    Returns (fields, error_detail)."""
    kind = data.get("discount_type") or ""
    raw = data.get("discount_value")
    none = {"discount_type": "", "discount_value": Decimal("0.00"), "discount_amount": Decimal("0.00")}
    if kind not in ("", "percent", "amount"):
        return None, {"discount": ["Choose a percentage or an amount for the discount."]}
    if not kind or raw in (None, ""):
        return none, None
    subtotal = sum((item["total_price"] for item in items), Decimal("0.00"))
    maximum = Decimal("100") if kind == "percent" else MAX_MONEY
    value, err = _parse_money(raw, "Discount", maximum)
    if err:
        return None, {"discount": [err]}
    if not value:
        return none, None
    if kind == "amount" and value > subtotal:
        return None, {"discount": [f"Discount cannot be more than the subtotal, {subtotal:,}."]}
    return {
        "discount_type": kind,
        "discount_value": value,
        "discount_amount": discount_for(kind, value, subtotal),
    }, None


def _parse_quantity(raw, index):
    qty = parse_strict_int(raw)
    if qty is None:
        return None, f"Item {index}: Quantity must be a whole number."
    if qty <= 0:
        return None, f"Item {index}: Quantity must be greater than zero."
    if qty > MAX_QUANTITY:
        return None, f"Item {index}: Quantity cannot exceed 2,147,483,647."
    return qty, None


def _parse_items(raw_items):
    """Validate nested items. Returns (items, error_detail)."""
    if not isinstance(raw_items, list):
        return None, {"items": ["Items must be a list."]}
    items = []
    for i, raw in enumerate(raw_items):
        idx = i + 1
        if not isinstance(raw, dict):
            return None, {"items": [f"Item {idx}: invalid payload."]}
        product_id = raw.get("product")
        unit_price_raw = raw.get("unit_price")
        cost_price_raw = raw.get("cost_price")
        quantity_raw = raw.get("quantity")
        if (
            product_id in (None, "")
            and unit_price_raw in (None, "")
            and quantity_raw in (None, "")
        ):
            continue
        if product_id in (None, ""):
            return None, {"items": [f"Item {idx}: Please select a product."]}
        if unit_price_raw in (None, ""):
            return None, {"items": [f"Item {idx}: Please enter a unit price."]}
        if quantity_raw in (None, ""):
            return None, {"items": [f"Item {idx}: Please enter a quantity."]}

        pid = parse_strict_int(product_id)
        if pid is None or pid <= 0 or pid > MAX_DB_INT:
            return None, {"items": [f"Item {idx}: Selected product is invalid."]}
        try:
            product = Product.objects.get(id=pid)
        except Product.DoesNotExist:
            return None, {"items": [f"Item {idx}: Selected product not found."]}

        unit_price, err = _parse_money(unit_price_raw, f"Item {idx}: Unit price")
        if err:
            return None, {"items": [err]}

        if cost_price_raw in (None, ""):
            cost_price = (product.cost_price or Decimal("0.00")).quantize(Decimal("0.01"))
        else:
            cost_price, err = _parse_money(cost_price_raw, f"Item {idx}: Cost price")
            if err:
                return None, {"items": [err]}

        quantity, err = _parse_quantity(quantity_raw, idx)
        if err:
            return None, {"items": [err]}

        total_price = (unit_price * quantity).quantize(Decimal("0.01"))
        if total_price > MAX_MONEY:
            return None, {
                "items": [f"Item {idx}: Line total cannot exceed 99,999,999.99."]
            }

        line_cost = (cost_price * quantity).quantize(Decimal("0.01"))
        if line_cost > MAX_MONEY:
            return None, {
                "items": [f"Item {idx}: Line cost cannot exceed 99,999,999.99."]
            }

        items.append(
            {
                "product": product,
                "unit_price": unit_price,
                "cost_price": cost_price,
                "quantity": quantity,
                "total_price": total_price,
            }
        )
    if not items:
        return None, {
            "items": ["Please add at least one complete item to the quote."]
        }
    return items, None


def _resolve_customer(data):
    customer_id = data.get("customer") or data.get("customer_profile")
    if customer_id in (None, ""):
        return None, {"customer": ["Please select a customer."]}
    cid = parse_strict_int(customer_id)
    if cid is None or cid <= 0 or cid > MAX_DB_INT:
        return None, {"customer": ["Selected customer not found."]}
    try:
        return Coustomer.objects.get(id=cid), None
    except Coustomer.DoesNotExist:
        return None, {"customer": ["Selected customer not found."]}


def _resolve_company(data, existing_quote=None):
    company_id = data.get("company_profile")
    if company_id in (None, ""):
        return None, None, None
    cid = parse_strict_int(company_id)
    if cid is None or cid <= 0 or cid > MAX_DB_INT:
        return None, None, {"company_profile": ["Selected company not found or inactive."]}
    try:
        company = Company.objects.get(id=cid)
    except Company.DoesNotExist:
        return None, None, {"company_profile": ["Selected company not found or inactive."]}

    if company.is_active:
        return company, company_snapshot_dict(company), None
    if existing_quote is not None and existing_quote.company_profile_id == company.id:
        snapshot = existing_quote.company_snapshot or company_snapshot_dict(company)
        return company, snapshot, None
    return None, None, {"company_profile": ["Selected company not found or inactive."]}


def _resolve_tax(data, existing_quote=None):
    tax_profile_id = data.get("tax_profile")
    if tax_profile_id in (None, ""):
        return None, Decimal("0.00"), "", None
    tid = parse_strict_int(tax_profile_id)
    if tid is None or tid <= 0 or tid > MAX_DB_INT:
        return None, None, None, {
            "tax_profile": ["Selected tax profile not found or inactive."]
        }
    try:
        tax_profile = Tax.objects.get(id=tid)
    except Tax.DoesNotExist:
        return None, None, None, {
            "tax_profile": ["Selected tax profile not found or inactive."]
        }

    if tax_profile.is_active:
        return tax_profile, tax_profile.rate, tax_profile.name, None
    if existing_quote is not None and existing_quote.tax_profile_id == tax_profile.id:
        return tax_profile, existing_quote.tax_rate, existing_quote.tax_name, None
    return None, None, None, {
        "tax_profile": ["Selected tax profile not found or inactive."]
    }


def _check_expected_updated_at(quote, raw_expected):
    if raw_expected is None:
        return None
    if not isinstance(raw_expected, str):
        return {
            "detail": (
                "This quote was modified since you opened it. "
                "Reload the page to see the latest changes before saving."
            )
        }
    parsed = parse_datetime(raw_expected)
    if parsed is None or parsed != quote.updated_at:
        return {
            "detail": (
                "This quote was modified since you opened it. "
                "Reload the page to see the latest changes before saving."
            )
        }
    return None


def _build_quote_items(quote, items, descriptions=None):
    """``descriptions`` holds, by product id, what the quote already says."""
    descriptions = descriptions or {}
    return [
        QuoteItem(
            quote=quote,
            product=item["product"],
            **product_snapshot_dict(item["product"])
            | (
                {"product_description": descriptions[item["product"].id]}
                if item["product"].id in descriptions
                else {}
            ),
            unit_price=item["unit_price"],
            cost_price=item["cost_price"],
            quantity=item["quantity"],
            total_price=item["total_price"],
        )
        for item in items
    ]


def _new_quote_defaults(companies, taxes):
    """What a new quote starts with: the company and tax of the last quote made,
    as long as they are still offered, else the only one there is."""
    last = (
        Quote.objects.order_by("-created_at", "-id")
        .values("company_profile_id", "tax_profile_id", "tax_rate")
        .first()
    )

    def pick(offered, used):
        ids = [row.id for row in offered]
        if used in ids:
            return used
        return ids[0] if len(ids) == 1 else None

    # A quote made without tax is followed by one without tax.
    untaxed = bool(last) and last["tax_profile_id"] is None and not last["tax_rate"]
    return {
        "company_profile": pick(companies, last and last["company_profile_id"]),
        "tax_profile": None if untaxed else pick(taxes, last and last["tax_profile_id"]),
    }


def _matching_quotes(qs, text):
    """Quotes found by their number, customer, phone or a line's saved name or model."""
    lines = QuoteItem.objects.filter(
        Q(product_name__icontains=text) | Q(product_model_number__icontains=text),
        quote=OuterRef("pk"),
    )
    match = Q(customer_name__icontains=text) | Q(customer_phone__icontains=text) | Exists(lines)
    number = parse_strict_int(text.removeprefix("#"))
    if number is not None and 0 < number <= MAX_DB_INT:
        match |= Q(id=number)
    return qs.filter(match)


class QuoteListCreateView(APIView):
    def get(self, request):
        qs = Quote.objects.prefetch_related("items", "delivery_notes")
        search = (request.query_params.get("search") or "").strip()
        quote_status = (request.query_params.get("status") or "").strip()
        customer_id = (request.query_params.get("customer_id") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()

        if search:
            qs = _matching_quotes(qs, search)
        if quote_status:
            qs = qs.filter(status=quote_status)
        if customer_id:
            # A chosen customer: a name match would also list "Khalid Ali Co." for "Ali".
            cid = parse_strict_int(customer_id)
            if cid is not None and 0 < cid <= MAX_DB_INT:
                qs = qs.filter(customer_profile_id=cid)
            else:
                qs = qs.none()
        if date_from:
            try:
                d = datetime.strptime(date_from, "%Y-%m-%d").date()
                qs = qs.filter(quote_date__date__gte=d)
            except ValueError:
                pass
        if date_to:
            try:
                d = datetime.strptime(date_to, "%Y-%m-%d").date()
                qs = qs.filter(quote_date__date__lte=d)
            except ValueError:
                pass

        qs = qs.order_by("-created_at")
        paginator = Paginator(qs, PAGE_SIZE)
        page = paginator.get_page(request.query_params.get("page") or 1)
        return Response(
            {
                "results": [_quote_list_payload(q) for q in page],
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "page_size": PAGE_SIZE,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
                "customer_id": customer_id,
                "date_from": date_from,
                "date_to": date_to,
            }
        )

    def post(self, request):
        data = request.data
        customer, err = _resolve_customer(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        company, company_snapshot, err = _resolve_company(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        tax_profile, tax_rate, tax_name, err = _resolve_tax(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        items, err = _parse_items(data.get("items") or [])
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        discount, err = _resolve_discount(data, items)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            now = timezone.now()
            quote = Quote.objects.create(
                **discount,
                customer_profile=customer,
                customer_name=customer.name,
                customer_phone=customer.phone or "",
                company_profile=company,
                company_snapshot=company_snapshot,
                tax_profile=tax_profile,
                tax_rate=tax_rate,
                tax_name=tax_name,
                updated_at=now,
            )
            QuoteItem.objects.bulk_create(_build_quote_items(quote, items))

        quote = _get_quote_or_404(_quote_qs(), quote.id)
        return Response(
            _quote_detail_payload(quote), status=status.HTTP_201_CREATED
        )


class QuoteDetailView(APIView):
    def get(self, request, quote_id):
        quote = _get_quote_or_404(_quote_qs(), quote_id)
        return Response(_quote_detail_payload(quote))

    def delete(self, request, quote_id):
        with transaction.atomic():
            quote = _get_quote_or_404(Quote, quote_id)
            if quote.delivery_notes.exists():
                return Response(
                    {
                        "detail": "Cannot delete a quote that has been converted to a delivery note."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            quote.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def put(self, request, quote_id):
        return self._update(request, quote_id)

    def patch(self, request, quote_id):
        return self._update(request, quote_id)

    def _update(self, request, quote_id):
        data = request.data
        with transaction.atomic():
            quote = _get_quote_or_404(Quote, quote_id)
            if quote.delivery_notes.exists():
                return Response(
                    {
                        "detail": (
                            "Cannot edit a quote that has a delivery note. "
                            "Delete the delivery note first to unlock it."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            conflict = _check_expected_updated_at(quote, data.get("updated_at"))
            if conflict:
                return Response(conflict, status=status.HTTP_409_CONFLICT)

            customer, err = _resolve_customer(data)
            if err:
                return Response(err, status=status.HTTP_400_BAD_REQUEST)
            company, company_snapshot, err = _resolve_company(
                data, existing_quote=quote
            )
            if err:
                return Response(err, status=status.HTTP_400_BAD_REQUEST)
            tax_profile, tax_rate, tax_name, err = _resolve_tax(
                data, existing_quote=quote
            )
            if err:
                return Response(err, status=status.HTTP_400_BAD_REQUEST)
            items, err = _parse_items(data.get("items") or [])
            if err:
                return Response(err, status=status.HTTP_400_BAD_REQUEST)
            discount, err = _resolve_discount(data, items)
            if err:
                return Response(err, status=status.HTTP_400_BAD_REQUEST)

            now = timezone.now()
            next_updated_at = (
                now
                if quote.updated_at is None or now > quote.updated_at
                else quote.updated_at + timedelta(microseconds=1)
            )
            quote.customer_profile = customer
            quote.customer_name = customer.name
            quote.customer_phone = customer.phone or ""
            quote.company_profile = company
            quote.company_snapshot = company_snapshot
            quote.tax_profile = tax_profile
            quote.tax_rate = tax_rate
            quote.tax_name = tax_name
            quote.updated_at = next_updated_at
            for field, value in discount.items():
                setattr(quote, field, value)
            quote.save()
            # A line that keeps its product keeps the description it was quoted with.
            descriptions = dict(
                quote.items.values_list("product_id", "product_description")
            )
            quote.items.all().delete()
            QuoteItem.objects.bulk_create(
                _build_quote_items(quote, items, descriptions)
            )

        quote = _get_quote_or_404(_quote_qs(), quote.id)
        return Response(_quote_detail_payload(quote))


def _unavailable(noun, profile, snapshot_name=""):
    """Why the copy cannot keep the company or tax of the quote, if so."""
    if profile is None:
        return f'The {noun} "{snapshot_name}" was deleted. Choose a {noun}.' if snapshot_name else None
    if profile.is_active:
        return None
    return f'The {noun} "{profile.name}" is no longer active. Choose a {noun}.'


class QuoteCopyView(APIView):
    """What a copy of a quote starts with. Nothing is saved: the copy is made as
    an ordinary new quote, so it takes its own snapshots of the products."""

    def get(self, request, quote_id):
        quote = _get_quote_or_404(
            Quote.objects.select_related(
                "customer_profile", "company_profile", "tax_profile"
            ).prefetch_related("items__product"),
            quote_id,
        )
        company, tax = quote.company_profile, quote.tax_profile
        company_note = _unavailable(
            "company", company, (quote.company_snapshot or {}).get("name", "")
        )
        tax_note = _unavailable("tax profile", tax)
        if tax is None and quote.tax_rate:
            percentage = (quote.tax_rate * 100).normalize()
            tax_note = (
                f"The copied quote had {percentage:f}% tax without a tax profile. "
                "Choose a tax profile."
            )
        return Response(
            {
                "customer": _customer_brief(quote.customer_profile),
                "company_profile": company.id if company and not company_note else None,
                "company_note": company_note,
                "tax_profile": tax.id if tax and not tax_note else None,
                "tax_note": tax_note,
                "tax_percentage": float(quote.get_effective_tax_rate_percentage()),
                "discount_type": quote.discount_type,
                "discount_value": _money(quote.discount_value),
                "items": [
                    {
                        "product": _product_brief(item.product),
                        "unit_price": str(item.unit_price),
                        "cost_price": str(item.cost_price),
                        "quantity": item.quantity,
                    }
                    for item in quote.items.all()
                ],
            }
        )


class QuoteAcceptView(APIView):
    def post(self, request, quote_id):
        quote = _get_quote_or_404(Quote, quote_id)
        if quote.status != "accepted":
            quote.status = "accepted"
            quote.save(update_fields=["status"])
        quote = _get_quote_or_404(_quote_qs(), quote.id)
        return Response(_quote_detail_payload(quote))


class QuoteUnacceptView(APIView):
    def post(self, request, quote_id):
        quote = _get_quote_or_404(Quote, quote_id)
        if quote.status != "active":
            quote.status = "active"
            quote.save(update_fields=["status"])
        quote = _get_quote_or_404(_quote_qs(), quote.id)
        return Response(_quote_detail_payload(quote))


class QuoteFormOptionsView(APIView):
    """Selector data for quote form + list customer filter."""

    def get(self, request):
        companies = list(Company.objects.filter(is_active=True).order_by("name"))
        taxes = list(Tax.objects.filter(is_active=True).order_by("name"))
        return Response(
            {
                "defaults": _new_quote_defaults(companies, taxes),
                "customers": [
                    _customer_brief(c)
                    for c in Coustomer.objects.all().order_by("name")
                ],
                "companies": [
                    {
                        "id": c.id,
                        "name": c.name,
                        "city": c.city or "",
                    }
                    for c in companies
                ],
                "tax_profiles": [
                    {
                        "id": t.id,
                        "name": t.name,
                        "percentage": float(t.percentage),
                    }
                    for t in taxes
                ],
                "manufacturers": list(
                    Product.objects.exclude(manfacturer="")
                    .values_list("manfacturer", flat=True)
                    .distinct()
                    .order_by("manfacturer")
                ),
            }
        )


class QuoteCustomerSelectorView(APIView):
    def get(self, request):
        search = (request.query_params.get("search") or "").strip()
        qs = Coustomer.objects.all().order_by("name")
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(phone__icontains=search))
        return Response(
            {"results": [_customer_brief(c) for c in qs[:50]], "total": qs.count()}
        )


class QuoteProductSelectorView(APIView):
    def get(self, request):
        search = (request.query_params.get("search") or "").strip()
        manufacturer = (request.query_params.get("manufacturer") or "").strip()
        qs = Product.objects.all().order_by("name")
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(model_number__icontains=search)
                | Q(manfacturer__icontains=search)
                | Q(description__icontains=search)
            )
        if manufacturer:
            qs = qs.filter(manfacturer=manufacturer)
        return Response(
            {"results": [_product_brief(p) for p in qs[:50]], "total": qs.count()}
        )


urlpatterns = [
    path("api/quotes/", QuoteListCreateView.as_view(), name="api_quote_list"),
    path(
        "api/quotes/form-options/",
        QuoteFormOptionsView.as_view(),
        name="api_quote_form_options",
    ),
    path(
        "api/quotes/selectors/customers/",
        QuoteCustomerSelectorView.as_view(),
        name="api_quote_customer_selector",
    ),
    path(
        "api/quotes/selectors/products/",
        QuoteProductSelectorView.as_view(),
        name="api_quote_product_selector",
    ),
    path(
        "api/quotes/<int:quote_id>/",
        QuoteDetailView.as_view(),
        name="api_quote_detail",
    ),
    path(
        "api/quotes/<int:quote_id>/copy/",
        QuoteCopyView.as_view(),
        name="api_quote_copy",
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
]
