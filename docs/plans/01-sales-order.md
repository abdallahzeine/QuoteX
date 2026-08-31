# Plan 1 — Sales Order

Convert an **accepted** Quote into a locked Sales Order (`SO-YYYY-NNNN`), with list/detail/print views.

Work is split between a **Backend agent** and a **Frontend agent** who work in parallel against the API contract in §3. The contract is the coordination artifact — do not change it without updating this file first.

---

## 1. Scope decisions (deviations from the rough sketch — read first)

1. **Quotes have no "accepted" state today.** `api_quote_views.py` hardcodes `"status": "Active"` in list payloads. So this plan includes a minimal prerequisite: a real `Quote.status` field (`active` / `accepted`) plus an accept action. Conversion is only allowed from `accepted` quotes.
2. **Price lock = hard lock.** There are no write endpoints for Sales Order items at all (no PUT/PATCH). The only mutation after creation is the status transition `confirmed → fulfilled`. An audit-logged "allow edits" mode is **out of scope**.
3. **One Sales Order per Quote** (`OneToOneField`). Re-converting the same quote returns 400 with the existing order's id.
4. Snapshots are **frozen** onto the Sales Order. `tax_rate` is the sole authoritative rate for all calculations — the `tax_profile` FK is kept for reference/auditing only and its `rate` is NEVER used in calculations. Later edits to the Quote do not affect the Sales Order.
5. **Document numbering** uses a new `DocumentCounter` table (SQLite-safe, incremented inside `transaction.atomic()`), format `SO-2026-0001`. The same counter serves Delivery Notes and Invoices in plans 2 and 3.
6. **No DELETE endpoint** for Sales Orders. Deleting a *Quote* that has been converted now returns 400 (app-level guard, matching the repo's delete-protection convention).
7. Printing stays client-side (`window.print()`), reusing the quote print layout (see Frontend F4). No server-side PDF.
8. **Error handling:** No try/except wrapping around conversion or status transitions. Database constraint violations (`IntegrityError`) and other errors propagate naturally to Django/DRF error handlers. Only expected business-logic errors (400 responses) are handled explicitly.
9. **Status transitions** use conditional updates (`filter().update()`) to prevent race conditions — not read-then-save.

## 2. Data model (`backend/models.py`)

```python
class Quote(models.Model):
    # ... existing fields ...
    status = models.CharField(
        max_length=20,
        choices=[("active", "Active"), ("accepted", "Accepted")],
        default="active",
    )

class DocumentCounter(models.Model):
    doc_type = models.CharField(max_length=10)        # "SO" | "DN" | "INV"
    year = models.PositiveIntegerField()
    last_seq = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("doc_type", "year")

    @classmethod
    def next_number(cls, doc_type):  # call inside transaction.atomic()
        year = timezone.now().year
        counter, _ = cls.objects.get_or_create(doc_type=doc_type, year=year)
        counter.last_seq = models.F("last_seq") + 1
        counter.save(update_fields=["last_seq"])
        counter.refresh_from_db()
        return f"{doc_type}-{year}-{counter.last_seq:04d}"

class SalesOrder(models.Model):
    order_number = models.CharField(max_length=20, unique=True)
    quote = models.OneToOneField(Quote, on_delete=models.PROTECT, related_name="sales_order")
    company_profile = models.ForeignKey("Company", on_delete=models.PROTECT,
                                        null=True, blank=True, related_name="sales_orders")
    customer_profile = models.ForeignKey("Coustomer", on_delete=models.PROTECT,
                                         related_name="sales_orders")
    tax_profile = models.ForeignKey("Tax", on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name="sales_orders")
    tax_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0.00)
    status = models.CharField(
        max_length=20,
        choices=[("confirmed", "Confirmed"), ("fulfilled", "Fulfilled")],
        default="confirmed",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # + subtotal(), tax_amount(), total(), get_effective_tax_rate(),
    #   get_effective_tax_rate_percentage(), get_tax_display_name()
    #   copied verbatim from Quote (same logic, items via self.items)

class SalesOrderItem(models.Model):
    sales_order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)  # snapshot, parity with QuoteItem
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
```

- Migration: `python manage.py makemigrations` → `0033_...`; then `migrate`. Existing quotes get `status="active"` by default — acceptable.
- Do **not** rename `Coustomer` / `manfacturer` (load-bearing misspellings, see AGENTS.md).

## 3. API contract (backend ↔ frontend)

All endpoints require session auth + CSRF on writes (global DRF config — nothing to add). Money is serialized as `"123.45"` strings; tax rates as `"0.1500"`.

> **Error handling:** Unexpected database errors return 500 (not wrapped in 400). This is intentional — 400 is reserved for business-logic validation failures only.

### Quote changes
- `POST /api/quotes/<id>/accept/` → `200` quote detail. Idempotent. Sets `status="accepted"`.
- `POST /api/quotes/<id>/convert-to-sales-order/` →
  - `201` Sales Order detail (shape below)
  - `400 {"detail": "Quote must be accepted before conversion."}`
  - `400 {"detail": "Quote already converted to a sales order.", "sales_order": <id>}`
- `GET /api/quotes/<id>/` detail payload **gains**:
  - `"status": "active" | "accepted"`
  - `"sales_order": {"id": 3, "order_number": "SO-2026-0001"} | null`
- `GET /api/quotes/` list payload: `"status"` now returns the real status instead of hardcoded `"Active"`.
- `DELETE /api/quotes/<id>/` → `400 {"detail": "..."}` when the quote has a sales order.

### Sales Order endpoints
- `GET /api/sales-orders/` — query params `page`, `customer` (name icontains), `status`, `date_from`, `date_to`. Response mirrors quote list envelope:
  ```json
  {
    "results": [{ "id": 1, "order_number": "SO-2026-0001",
                  "quote": {"id": 7}, "customer": {"id": 2, "name": "Acme", "phone": ""},
                  "status": "confirmed", "created_at": "2026-07-31T10:00:00Z",
                  "total": "46.00" }],
    "count": 1, "page": 1, "num_pages": 1, "page_size": 10,
    "has_next": false, "has_previous": false, "start_index": 1, "end_index": 1,
    "customer": "", "status": "", "date_from": "", "date_to": ""
  }
  ```
- `GET /api/sales-orders/<id>/` →
  ```json
  { "id": 1, "order_number": "SO-2026-0001",
    "quote": {"id": 7, "quote_date": "2026-07-30T09:00:00Z"},
    "customer": {"id": 2, "name": "Acme", "phone": ""},
    "company": {"id": 1, "name": "...", "email": "", "phone": "", "tax_code": "", "city": "", "full_address": ""},
    "tax_profile": {"id": 1, "name": "VAT", "rate": "0.1500", "percentage": 15.0, "is_active": true},
    "tax_rate": "0.1500", "effective_tax_rate": "0.1500", "effective_tax_rate_percentage": 15.0,
    "tax_display_name": "VAT",
    "status": "confirmed", "created_at": "...",
    "items": [{ "id": 1, "product": {"id": 5, "name": "Widget", "model_number": "W-1", "manfacturer": "ACME"},
                "unit_price": "20.00", "quantity": 2, "total_price": "40.00" }],
    "subtotal": "40.00", "tax_amount": "6.00", "total": "46.00" }
  ```
  (No cost/profit fields in the payload — the DB keeps `cost_price` only as a snapshot.)
- `POST /api/sales-orders/<id>/fulfill/` → `200` detail; `400 {"detail": ...}` if already fulfilled.
- No PUT/PATCH/DELETE on `/api/sales-orders/*` (DRF returns 405 — that *is* the price lock).

## 4. Backend agent tasks

> Work from repo root with `.venv` active. Verify with `python manage.py test` after each milestone.

- [x] **B0 (optional, recommended) — shared payload helpers.** Extract `PAGE_SIZE`, `_money`, `_rate`, `_customer_brief`, `_company_brief`, `_tax_brief`, `_product_brief` from `backend/views/api_quote_views.py` into `backend/views/api_payloads.py`; update quote views to import them. Zero behavior change; existing tests must stay green. (If skipped, duplicate the helpers in the new module instead.)
- [x] **B1 — Models.** Add `Quote.status`, `DocumentCounter`, `SalesOrder`, `SalesOrderItem` to `backend/models.py` exactly as §2. Copy the money methods from `Quote` onto `SalesOrder` unchanged.
- [x] **B2 — Migrate.** `python manage.py makemigrations` then `python manage.py migrate`. Sanity-check the migration only adds the new field/tables.
- [x] **B3 — Views.** New module `backend/views/api_sales_order_views.py` (follow `api_quote_views.py` style — plain `APIView`, module-level `urlpatterns`):
  - `_sales_order_list_payload`, `_sales_order_detail_payload`, `_so_qs()` with `select_related`/prefetch.
  - `SalesOrderListView.get` (filters + `Paginator`, `PAGE_SIZE = 10`).
  - `SalesOrderDetailView.get`.
  - `SalesOrderFulfillView.post` — flip `confirmed → fulfilled`.
  - `QuoteAcceptView.post` — set quote `status="accepted"`, return quote detail payload.
  - `QuoteConvertToSalesOrderView.post` — guards per §3, then inside `transaction.atomic()`: `DocumentCounter.next_number("SO")`, create `SalesOrder` copying company/customer/tax fields from the quote, `bulk_create` `SalesOrderItem`s from quote items (unit_price, cost_price, quantity, total_price copied verbatim). Return 201 detail.
  - Conversion is the only creation path — no generic POST on `/api/sales-orders/`.
- [x] **B4 — Quote view edits.** In `api_quote_views.py`: real `status` in list + detail payloads; `sales_order` brief in detail payload; 400 guard in `QuoteDetailView.delete` when `quote.sales_order` exists.
- [x] **B5 — URLs.** `path("", include(api_sales_order_views.urlpatterns))` in `backend/urls.py`.
- [x] **B6 — Admin.** Register `SalesOrder` (list_display: order_number, customer, status, created_at; readonly items inline) in `backend/admin.py`. `DocumentCounter` does not need admin.
- [x] **B7 — Tests.** New module `backend/tests_sales_docs.py` (keep `backend/tests.py` untouched; follow its `APIClient` + `force_authenticate` style):
  - accept → convert happy path: 201, `order_number` matches `SO-\d{4}-\d{4}`, items/prices copied, totals equal quote totals (with tax profile).
  - convert without accept → 400; double convert → 400.
  - PUT/PATCH on `/api/sales-orders/<id>/` → 405 (price lock).
  - fulfill → 200 + status; second fulfill → 400.
  - DELETE converted quote → 400; DELETE unconverted quote still 204.
  - two conversions in the same year → sequential numbers.
- [x] **B8 — AGENTS.md.** Add a short "Sales Orders" note: models, conversion endpoints, `DocumentCounter` numbering, price-lock = no write endpoints.

**Backend done when:** `python manage.py test` is green (existing + new tests) and the contract in §3 responds as specified via the dev server.

## 5. Frontend agent tasks

> Work in `frontend/`. Verify with `npm run build` (this is the typecheck) and `npm run lint`. You can build against the §3 contract before the backend lands; do a final integration pass with `npm run dev` after.

- [x] **F1 — API client.** New `frontend/src/api/salesOrders.ts`, mirroring `api/quotes.ts` style: `SalesOrderListItem`, `SalesOrderDetail`, `SalesOrderListParams/Response` types; `fetchSalesOrders`, `fetchSalesOrder`, `acceptQuote(id)`, `convertQuoteToSalesOrder(id)`, `fulfillSalesOrder(id)`. Also add `status: string` and `sales_order: { id: number; order_number: string } | null` to `QuoteDetail` in `api/quotes.ts`.
- [x] **F2 — Quote actions.** In `pages/QuoteDetailPage.tsx`:
  - status badge near the title (`Active` / `Accepted`);
  - "Mark as Accepted" button (visible when `status === "active"`) → `acceptQuote` → refetch;
  - "Convert to Sales Order" button (visible when `accepted && !sales_order`) → confirm via existing `components/ui/ConfirmDialog.tsx` → `convertQuoteToSalesOrder` → `navigate(`/sales-orders/${so.id}/`)`; surface 400 `detail` via `shared/apiError.ts`;
  - when `sales_order` exists, show a link chip "Sales Order SO-2026-0001 →" instead.
  - Show the real status in `QuoteTable` (it already renders `status`, currently hardcoded server-side — no change needed once backend returns real values).
- [x] **F3 — Sales Order pages.**
  - `pages/SalesOrdersPage.tsx` — paginated table (order number, quote id link, customer, date, total, status badge), filters: customer text + status select + date range. Reuse `PageHeader`, `Pagination`, `AsyncState`, `QuoteFilters` patterns.
  - `pages/SalesOrderDetailPage.tsx` — parties panel, read-only items table (product, qty, unit price, total), subtotal/tax/total panel, status badge, "Mark as Fulfilled" button (when `confirmed`), "Print Preview" link. No edit controls anywhere — the lock must be visible in the UI.
- [x] **F4 — Print (shared groundwork for all 3 plans).** Generalize the quote print layout so plans 2–3 reuse it:
  - Extract `features/quotes/components/QuotePrintDocument.tsx` into `features/print/components/PrintDocument.tsx` with props: `title` (`"QUOTE" | "SALES ORDER" | "DELIVERY NOTE" | "INVOICE"`), `numberLabel` + `number`, `date`, `customer`, company fields, `items`, `showPrices: boolean`, `totals: { subtotal, taxLabel, taxAmount, total } | null`, `terms: string[]`, `extraSection?: ReactNode`.
  - Keep `QuotePrintDocument` as a thin adapter over `PrintDocument` — **quote print output must be pixel-identical** (verify by printing an existing quote before/after).
  - New `SalesOrderPrintDocument` adapter (title "SALES ORDER", prices shown, quote number referenced in header) + `pages/SalesOrderPrintPage.tsx` fetching `/api/sales-orders/<id>/` + company (same pattern as `QuotePrintPage`, reuse `pages/quote-print.css`).
- [x] **F5 — Routes & nav.** `App.tsx`: `/sales-orders/`, `/sales-orders/:id/`, `/sales-orders/:id/print/` (print route outside `AppLayout`, like the quote print route). `AppLayout.tsx` NAV: add "Sales Orders" after Quotes; **rename** the existing "Quotes & Invoices" label to "Quotes" (real invoices arrive in plan 3).
- [x] **F6 — Checks.** `npm run build && npm run lint` clean; manual smoke: quote → accept → convert → SO detail → fulfill → print.

**Frontend done when:** build + lint pass and the full flow works against the dev backend.

## 6. Sequencing & handoff

1. Both agents start in parallel. Frontend codes strictly to §3 (types + fetchers first).
2. Backend merges first; frontend then does one integration pass (no design changes expected if the contract held).
3. Contract changes: whoever needs one edits §3 in this file and pings the other agent — never drift silently.
4. Plan 2 (Delivery Note) backend depends on `SalesOrder` existing; start it only after this plan's backend merges. Frontend F4 (generic `PrintDocument`) must land before plans 2–3 print pages.

## 7. Acceptance criteria

- [x] Accepted quote converts to `SO-YYYY-NNNN` with identical items, prices, and totals; quote shows the linked order.
- [x] Non-accepted quote cannot convert; re-conversion returns 400.
- [x] No API or UI path edits SO items/prices (405 from API; no edit controls in UI).
- [x] Status flows `confirmed → fulfilled` via button; list/detail show status + linked quote.
- [x] Sales order prints on the quote layout, titled "SALES ORDER".
- [x] Changing a Tax rate after conversion does NOT affect existing Sales Order totals (`tax_rate` is frozen).
- [x] `python manage.py test`, `npm run build`, `npm run lint` all pass; AGENTS.md updated.
