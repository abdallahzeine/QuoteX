from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Company, Coustomer, Product, Quote, QuoteItem, Tax
from .api_payloads import (
    PAGE_SIZE,
    _company_brief,
    _customer_brief,
    _money,
    _product_brief,
    _rate,
    _tax_brief,
)


def _item_payload(item):
    return {
        "id": item.id,
        "product": _product_brief(item.product),
        "unit_price": str(item.unit_price),
        "cost_price": str(item.cost_price),
        "quantity": item.quantity,
        "total_price": str(item.total_price),
        "item_cost_total": _money(item.item_cost_total),
        "item_profit": _money(item.item_profit),
        "item_profit_margin": float(item.item_profit_margin),
    }


def _quote_list_payload(quote):
    return {
        "id": quote.id,
        "customer": _customer_brief(quote.customer_profile),
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "created_at": quote.created_at.isoformat() if quote.created_at else None,
        "total": _money(quote.total()),
        "status": quote.status,
    }


def _sales_order_brief(quote):
    sales_order = getattr(quote, "sales_order", None)
    if sales_order is None:
        return None
    return {"id": sales_order.id, "order_number": sales_order.order_number}


def _quote_delivery_note_brief(note):
    return {"id": note.id, "delivery_number": note.delivery_number, "status": note.status}


def _quote_invoice_brief(invoice):
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "status": invoice.status,
    }


def _quote_detail_payload(quote):
    items = list(quote.items.select_related("product").all())
    return {
        "id": quote.id,
        "customer": _customer_brief(quote.customer_profile),
        "company": _company_brief(quote.company_profile),
        "tax_profile": _tax_brief(quote.tax_profile),
        "status": quote.status,
        "sales_order": _sales_order_brief(quote),
        "delivery_notes": [_quote_delivery_note_brief(n) for n in quote.delivery_notes.all()],
        "invoices": [_quote_invoice_brief(i) for i in quote.invoices.all()],
        "tax_rate": _rate(quote.tax_rate),
        "effective_tax_rate": _rate(quote.get_effective_tax_rate()),
        "effective_tax_rate_percentage": float(
            quote.get_effective_tax_rate_percentage()
        ),
        "tax_display_name": quote.get_tax_display_name(),
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "created_at": quote.created_at.isoformat() if quote.created_at else None,
        "items": [_item_payload(i) for i in items],
        "subtotal": _money(quote.subtotal()),
        "tax_amount": _money(quote.tax_amount()),
        "total": _money(quote.total()),
        "total_cost": _money(quote.total_cost()),
        "total_profit": _money(quote.total_profit()),
        "profit_margin_percentage": float(quote.profit_margin_percentage()),
    }


def _quote_qs():
    return Quote.objects.select_related(
        "customer_profile", "company_profile", "tax_profile", "sales_order"
    ).prefetch_related("items__product", "delivery_notes", "invoices")


def _parse_items(raw_items):
    """Validate nested items. Returns (items, error_detail)."""
    if not isinstance(raw_items, list):
        return None, {"items": ["Items must be a list."]}
    items = []
    for i, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            return None, {"items": [f"Item {i + 1}: invalid payload."]}
        product_id = raw.get("product")
        unit_price_raw = raw.get("unit_price")
        cost_price_raw = raw.get("cost_price")
        quantity_raw = raw.get("quantity")
        if product_id in (None, "") and unit_price_raw in (None, "") and quantity_raw in (
            None,
            "",
        ):
            continue
        if product_id in (None, ""):
            return None, {"items": [f"Item {i + 1}: Please select a product."]}
        if unit_price_raw in (None, ""):
            return None, {"items": [f"Item {i + 1}: Please enter a unit price."]}
        if quantity_raw in (None, ""):
            return None, {"items": [f"Item {i + 1}: Please enter a quantity."]}
        try:
            product = Product.objects.get(id=product_id)
            unit_price = Decimal(str(unit_price_raw))
            quantity = int(quantity_raw)
            if cost_price_raw in (None, ""):
                cost_price = product.cost_price or Decimal("0")
            else:
                cost_price = Decimal(str(cost_price_raw))
        except (Product.DoesNotExist, InvalidOperation, ValueError, TypeError):
            return None, {
                "items": [f"Item {i + 1}: product or prices are invalid."]
            }
        if quantity <= 0:
            return None, {"items": [f"Item {i + 1}: Quantity must be greater than zero."]}
        if unit_price < 0:
            return None, {"items": [f"Item {i + 1}: Unit price cannot be negative."]}
        if cost_price < 0:
            return None, {"items": [f"Item {i + 1}: Cost price cannot be negative."]}
        items.append(
            {
                "product": product,
                "unit_price": unit_price,
                "cost_price": cost_price,
                "quantity": quantity,
                "total_price": unit_price * quantity,
            }
        )
    if not items:
        return None, {
            "items": ["Please add at least one complete item to the quote."]
        }
    return items, None


def _resolve_customer(data):
    customer_id = data.get("customer") or data.get("customer_profile")
    if not customer_id:
        return None, {"customer": ["Please select a customer."]}
    try:
        return Coustomer.objects.get(id=customer_id), None
    except (Coustomer.DoesNotExist, ValueError, TypeError):
        return None, {"customer": ["Selected customer not found."]}


def _resolve_company(data):
    company_id = data.get("company_profile")
    if not company_id:
        return None, None
    try:
        return Company.objects.get(id=company_id, is_active=True), None
    except (Company.DoesNotExist, ValueError, TypeError):
        return None, {"company_profile": ["Selected company not found or inactive."]}


def _resolve_tax(data):
    tax_profile = None
    tax_rate = Decimal("0.00")
    tax_profile_id = data.get("tax_profile")
    if tax_profile_id:
        try:
            tax_profile = Tax.objects.get(id=tax_profile_id, is_active=True)
            tax_rate = tax_profile.rate
        except (Tax.DoesNotExist, ValueError, TypeError):
            return None, None, {
                "tax_profile": ["Selected tax profile not found or inactive."]
            }
    return tax_profile, tax_rate, None


class QuoteListCreateView(APIView):
    def get(self, request):
        qs = Quote.objects.select_related("customer_profile").all()
        customer = (request.query_params.get("customer") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()

        if customer:
            qs = qs.filter(customer_profile__name__icontains=customer)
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
                "customer": customer,
                "date_from": date_from,
                "date_to": date_to,
            }
        )

    def post(self, request):
        data = request.data
        customer, err = _resolve_customer(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        company, err = _resolve_company(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        tax_profile, tax_rate, err = _resolve_tax(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        items, err = _parse_items(data.get("items") or [])
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                quote = Quote.objects.create(
                    customer_profile=customer,
                    company_profile=company,
                    tax_profile=tax_profile,
                    tax_rate=tax_rate,
                )
                QuoteItem.objects.bulk_create(
                    [
                        QuoteItem(
                            quote=quote,
                            product=item["product"],
                            unit_price=item["unit_price"],
                            cost_price=item["cost_price"],
                            quantity=item["quantity"],
                            total_price=item["total_price"],
                        )
                        for item in items
                    ]
                )
        except Exception as e:
            return Response(
                {"detail": f"Could not create quote: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        quote = get_object_or_404(_quote_qs(), id=quote.id)
        return Response(
            _quote_detail_payload(quote), status=status.HTTP_201_CREATED
        )


class QuoteDetailView(APIView):
    def get(self, request, quote_id):
        quote = get_object_or_404(_quote_qs(), id=quote_id)
        return Response(_quote_detail_payload(quote))

    def delete(self, request, quote_id):
        quote = get_object_or_404(Quote, id=quote_id)
        if getattr(quote, "sales_order", None) is not None:
            return Response(
                {
                    "detail": "Cannot delete a quote that has been converted to a sales order."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if quote.delivery_notes.exists() or quote.invoices.exists():
            return Response(
                {
                    "detail": "Cannot delete a quote that has been converted to a delivery note or invoice."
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
        quote = get_object_or_404(_quote_qs(), id=quote_id)
        data = request.data
        customer, err = _resolve_customer(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        company, err = _resolve_company(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        tax_profile, tax_rate, err = _resolve_tax(data)
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        items, err = _parse_items(data.get("items") or [])
        if err:
            return Response(err, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                quote.customer_profile = customer
                quote.company_profile = company
                quote.tax_profile = tax_profile
                quote.tax_rate = tax_rate
                quote.save()
                quote.items.all().delete()
                QuoteItem.objects.bulk_create(
                    [
                        QuoteItem(
                            quote=quote,
                            product=item["product"],
                            unit_price=item["unit_price"],
                            cost_price=item["cost_price"],
                            quantity=item["quantity"],
                            total_price=item["total_price"],
                        )
                        for item in items
                    ]
                )
        except Exception as e:
            return Response(
                {"detail": f"Could not update quote: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        quote = get_object_or_404(_quote_qs(), id=quote.id)
        return Response(_quote_detail_payload(quote))


class QuoteFormOptionsView(APIView):
    """Selector data for quote form + list customer filter."""

    def get(self, request):
        return Response(
            {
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
                    for c in Company.objects.filter(is_active=True).order_by("name")
                ],
                "tax_profiles": [
                    {
                        "id": t.id,
                        "name": t.name,
                        "rate": _rate(t.rate),
                        "percentage": float(t.get_percentage()),
                    }
                    for t in Tax.objects.filter(is_active=True).order_by("name")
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
        qs = qs[:50]
        return Response({"results": [_customer_brief(c) for c in qs]})


class QuoteProductSelectorView(APIView):
    def get(self, request):
        search = (request.query_params.get("search") or "").strip()
        manufacturer = (request.query_params.get("manufacturer") or "").strip()
        qs = Product.objects.all().order_by("name")
        if search:
            qs = qs.filter(
                Q(name__icontains=search) | Q(model_number__icontains=search)
            )
        if manufacturer:
            qs = qs.filter(manfacturer=manufacturer)
        qs = qs[:50]
        return Response({"results": [_product_brief(p) for p in qs]})


# Module list only — not wired into backend/urls.py yet.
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
]
