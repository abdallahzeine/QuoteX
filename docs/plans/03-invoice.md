# Plan 3 — Invoice

Create an Invoice (`INV-YYYY-NNNN`) from a Sales Order (optionally via a Delivery Note), with full pricing, tax, totals, an `unpaid → paid` payment status, and print.

**Requires Plan 2 merged.** The `delivery_note` FK references `DeliveryNote` which must exist. Same agent split against the §3 contract.

---

## 1. Scope decisions

1. **One invoice per Sales Order** (`OneToOneField`). Re-invoicing the same SO returns 400 with the existing invoice id. Credit notes / partial invoicing are **out of scope**.
2. **Two creation paths**: from the Sales Order directly, or from a Delivery Note (which resolves its SO and records the link). Prices always come from the **Sales Order's** locked items — delivery notes carry no prices.
3. **Frozen financial snapshot:** `tax_rate` is the sole authoritative rate for all calculations — the `tax_profile` FK is kept for reference only. Company, customer, tax profile, and items are copied onto the invoice (same pattern as Sales Order). No item editing endpoints — an invoice is immutable except for payment status.
4. **Payment status is minimal by design** ("for later use"): `status` (`unpaid`/`paid`), `paid_at`, plus optional free-text `payment_method` / `payment_reference`. Both `mark-paid` and `mark-unpaid` exist so mistakes are correctable. A real payments ledger is out of scope.
5. **Totals reuse the Quote tax math exactly** (profile rate when active, else manual `tax_rate`) — same methods copied onto the model, keeping all three documents consistent.
6. Numbering via `DocumentCounter.next_number("INV")` → `INV-2026-0001`. No DELETE endpoint (admin only).
7. **Error handling:** No try/except wrapping around creation or status transitions. Database constraint violations propagate naturally.
8. **Status transitions** use conditional updates to prevent race conditions.

## 2. Data model (`backend/models.py`)

```python
class Invoice(models.Model):
    invoice_number = models.CharField(max_length=20, unique=True)
    sales_order = models.OneToOneField("SalesOrder", on_delete=models.PROTECT,
                                       related_name="invoice")
    delivery_note = models.ForeignKey("DeliveryNote", on_delete=models.PROTECT,
                                      null=True, blank=True, related_name="invoices")
    company_profile = models.ForeignKey("Company", on_delete=models.PROTECT,
                                        null=True, blank=True, related_name="invoices")
    customer_profile = models.ForeignKey("Coustomer", on_delete=models.PROTECT,
                                         related_name="invoices")
    tax_profile = models.ForeignKey("Tax", on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name="invoices")
    tax_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0.00)
    status = models.CharField(
        max_length=20,
        choices=[("unpaid", "Unpaid"), ("paid", "Paid")],
        default="unpaid",
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(max_length=50, blank=True, default="")
    payment_reference = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    # + subtotal(), tax_amount(), total(), get_effective_tax_rate(),
    #   get_effective_tax_rate_percentage(), get_tax_display_name()
    #   copied verbatim from Quote/SalesOrder

class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)  # snapshot parity
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
```

- Migration: `python manage.py makemigrations` → `0035_...`; then `migrate`.

## 3. API contract (backend ↔ frontend)

Session auth + CSRF; money as `"123.45"` strings; tax rates as `"0.1500"`.

### Endpoints
- `GET /api/invoices/` — params `page`, `customer`, `status`, `date_from`, `date_to`. Standard pagination envelope.
  ```json
  { "results": [{ "id": 1, "invoice_number": "INV-2026-0001",
                  "sales_order": {"id": 1, "order_number": "SO-2026-0001"},
                  "customer": {"id": 2, "name": "Acme", "phone": ""},
                  "status": "unpaid", "total": "46.00", "created_at": "..." }],
    "count": 1, "page": 1, "num_pages": 1, "page_size": 10,
    "has_next": false, "has_previous": false, "start_index": 1, "end_index": 1,
    "customer": "", "status": "", "date_from": "", "date_to": "" }
  ```
- `GET /api/invoices/<id>/` →
  ```json
  { "id": 1, "invoice_number": "INV-2026-0001",
    "sales_order": {"id": 1, "order_number": "SO-2026-0001"},
    "delivery_note": {"id": 1, "delivery_number": "DN-2026-0001"},
    "customer": {"id": 2, "name": "Acme", "phone": ""},
    "company": {"id": 1, "name": "...", "email": "", "phone": "", "tax_code": "", "city": "", "full_address": ""},
    "tax_profile": {"id": 1, "name": "VAT", "rate": "0.1500", "percentage": 15.0, "is_active": true},
    "tax_rate": "0.1500", "effective_tax_rate": "0.1500", "effective_tax_rate_percentage": 15.0,
    "tax_display_name": "VAT",
    "status": "unpaid", "paid_at": null, "payment_method": "", "payment_reference": "",
    "created_at": "...",
    "items": [{ "id": 1, "product": {"id": 5, "name": "Widget", "model_number": "W-1", "manfacturer": "ACME"},
                "unit_price": "20.00", "quantity": 2, "total_price": "40.00" }],
    "subtotal": "40.00", "tax_amount": "6.00", "total": "46.00" }
  ```
  (`delivery_note` and `company` may be `null`.)
- `POST /api/sales-orders/<id>/create-invoice/` — optional body `{ "delivery_note": <id> }` (must belong to this SO, else 400). → `201` invoice detail; `400 {"detail": "Sales order already has an invoice.", "invoice": <id>}` on duplicates.
- `POST /api/delivery-notes/<id>/create-invoice/` — resolves the note's SO, links the note. Same responses as above. (Ship only if Plan 2 is merged.)
- `POST /api/invoices/<id>/mark-paid/` — optional body `{ "payment_method": "bank", "payment_reference": "TX-123" }`. Sets `status="paid"`, `paid_at=now` → `200` detail. `400` if already paid.
- `POST /api/invoices/<id>/mark-unpaid/` — resets `status="unpaid"`, clears `paid_at` → `200` detail. `400` if already unpaid.
- No PUT/PATCH/DELETE on `/api/invoices/*` (405 — invoice immutability).

### Payload extensions (small backend tasks here)
- `GET /api/sales-orders/<id>/` gains `"invoice": {"id": 1, "invoice_number": "INV-2026-0001", "status": "unpaid"} | null`.
- `GET /api/delivery-notes/<id>/` gains `"invoices": [{"id": 1, "invoice_number": "INV-2026-0001", "status": "paid"}]`.

## 4. Backend agent tasks

- [ ] **B1 — Models + migration.** `Invoice`, `InvoiceItem` per §2; `makemigrations` + `migrate`.
- [ ] **B2 — Views.** New `backend/views/api_invoice_views.py`:
  - payload builders (list/detail) reusing `api_payloads` helpers;
  - `InvoiceListView.get` (filters + paginator);
  - `InvoiceDetailView.get`;
  - `SalesOrderCreateInvoiceView.post` — validate optional `delivery_note` belongs to the SO; inside `transaction.atomic()`: `DocumentCounter.next_number("INV")`, create invoice copying company/customer/tax from the SO, `bulk_create` items from SO items verbatim; 201;
  - `DeliveryNoteCreateInvoiceView.post` — same, resolving SO via the note (only with Plan 2 merged);
  - `InvoiceMarkPaidView.post` / `InvoiceMarkUnpaidView.post` per §3.
- [ ] **B3 — Payload extensions.** Add `invoice` brief to SO detail payload; `invoices` brief to DN detail payload (if Plan 2 merged).
- [ ] **B4 — URLs.** Include `api_invoice_views.urlpatterns` in `backend/urls.py`.
- [ ] **B5 — Admin.** Register `Invoice` with items inline; list_display number/SO/status/paid_at.
- [ ] **B6 — Tests** (`InvoiceTests` in `backend/tests_sales_docs.py`):
  - create from SO → 201, `INV-YYYY-NNNN`, totals match the quote-tax math (profile + manual-rate cases);
  - create from DN links the note and produces identical totals;
  - duplicate invoice per SO → 400 (both paths);
  - `delivery_note` from a *different* SO → 400;
  - mark-paid sets `paid_at` + optional method/reference; repeat → 400; mark-unpaid resets;
  - PUT/PATCH → 405; unauthenticated POST → 403;
  - numbering sequences independently from SO/DN counters.
- [ ] **B7 — AGENTS.md.** Finish the sales-docs section: full chain `Quote →(accepted)→ SalesOrder → DeliveryNote(s) / Invoice`, endpoint map, numbering table, immutability rules.

**Backend done when:** `python manage.py test` green; contract verified on the dev server.

## 5. Frontend agent tasks

- [ ] **F1 — API client.** `frontend/src/api/invoices.ts`: `InvoiceListItem`, `InvoiceDetail`, `fetchInvoices`, `fetchInvoice`, `createInvoiceFromSalesOrder(salesOrderId, deliveryNoteId?)`, `createInvoiceFromDeliveryNote(deliveryNoteId)`, `markInvoicePaid(id, { payment_method?, payment_reference? }?)`, `markInvoiceUnpaid(id)`.
- [ ] **F2 — Pages.**
  - `pages/InvoicesPage.tsx` — paginated table (invoice number, linked SO, customer, date, total, Paid/Unpaid badge), filters: customer + status + date range.
  - `pages/InvoiceDetailPage.tsx` — parties panel, full items table with unit price + line totals, subtotal / tax (with `tax_display_name`) / total panel, status badge with `paid_at` and payment details when paid, "Mark as Paid" button (small dialog with optional method/reference inputs), "Mark as Unpaid" for corrections (behind `ConfirmDialog`), "Print Preview" link. No item editing controls.
- [ ] **F3 — Integration buttons.** `SalesOrderDetailPage`: "Create Invoice" button (hidden when `invoice` exists; show link chip instead). `DeliveryNoteDetailPage`: "Create Invoice" button → `createInvoiceFromDeliveryNote` (only if Plan 2 merged).
- [ ] **F4 — Print.** `InvoicePrintDocument` adapter over the generic `PrintDocument`: title "INVOICE", prices shown, totals shown, terms line "Payment due within 30 days" (plus company terms), and a "Payment status: PAID/UNPAID" line near the totals. New `pages/InvoicePrintPage.tsx` (same fetch pattern, reuse `quote-print.css`).
- [ ] **F5 — Routes & nav.** `App.tsx`: `/invoices/`, `/invoices/:id/`, `/invoices/:id/print/` (print outside `AppLayout`). `AppLayout.tsx` NAV: add "Invoices" after "Delivery Notes". (Confirm the old "Quotes & Invoices" label was renamed to "Quotes" in Plan 1.)
- [ ] **F6 — Checks.** `npm run build && npm run lint`; smoke: quote → accept → SO → invoice → mark paid → print shows full pricing/tax/totals + PAID.

**Frontend done when:** build + lint pass; full chain works end-to-end.

## 6. Sequencing & handoff

1. Required order: Plan 1 → Plan 2 → Plan 3 (each: backend merges, then frontend integration pass).
2. Within the plan, both agents work in parallel against §3; frontend builds types/fetchers first and integrates after the backend merge.
3. After this plan ships, the document chain is complete: **Quote → Sales Order → Delivery Note / Invoice**, all printable from the SPA.

## 7. Acceptance criteria

- [ ] `INV-YYYY-NNNN` auto-increments independently; one invoice per SO enforced with a 400 on duplicates.
- [ ] Duplicate invoice creation under concurrency returns the documented 400 (not a server error).
- [ ] Invoice can be created from an SO or from a DN; prices/tax/totals identical to the SO's locked values.
- [ ] Changing a Tax rate after invoice creation does NOT affect existing Invoice totals.
- [ ] `unpaid → paid` records `paid_at` (+ optional method/reference); `mark-unpaid` corrects mistakes; both reject repeats with 400.
- [ ] No API or UI path edits invoice items (405 / no controls).
- [ ] List/detail show status and linked SO/DN; print shows full pricing, tax, totals, and payment status.
- [ ] `python manage.py test`, `npm run build`, `npm run lint` pass; AGENTS.md documents the full chain.
