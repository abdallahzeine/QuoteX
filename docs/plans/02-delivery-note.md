# Plan 2 — Delivery Note

Create a price-free Delivery Note (`DN-YYYY-NNNN`) from a Sales Order, track `pending → delivered`, capture a receipt confirmation, and print without price columns.

**Depends on:** Plan 1 backend merged (`SalesOrder`, `DocumentCounter`, `api_payloads` helpers) and Plan 1 frontend F4 (generic `PrintDocument`). Same agent split: Backend agent and Frontend agent work in parallel against the §3 contract.

---

## 1. Scope decisions

1. **Multiple delivery notes per Sales Order** are allowed (plain FK, not 1:1) — real deliveries are often split. Each note copies the SO's full item list in v1; partial-quantity editing is **out of scope**.
2. **No prices anywhere** — not in the DB item rows, not in payloads, not in the UI, not in print. Customer/company are read through the linked Sales Order (no duplicated columns on the note).
3. **Receipt confirmation = manual mark**: a `received_by` text field (name of whoever signed) captured when marking delivered. Digital signature image upload is **out of scope** (noted as a future extension).
4. **Status toggle is one-way** `pending → delivered` via a deliver action that stamps `delivery_date`. No "reopen" in v1.
5. **SO fulfillment stays manual** (Plan 1). Auto-fulfilling the SO when all its notes are delivered is a possible later automation — explicitly out of scope here.
6. No DELETE endpoint for delivery notes (ops can use Django admin).
7. **Error handling:** No try/except wrapping around creation or status transitions. Errors propagate naturally.
8. **Status transitions** use conditional updates (`filter().update()`) to prevent race conditions.

## 2. Data model (`backend/models.py`)

```python
class DeliveryNote(models.Model):
    delivery_number = models.CharField(max_length=20, unique=True)
    sales_order = models.ForeignKey("SalesOrder", on_delete=models.PROTECT,
                                    related_name="delivery_notes")
    status = models.CharField(
        max_length=20,
        choices=[("pending", "Pending"), ("delivered", "Delivered")],
        default="pending",
    )
    delivery_date = models.DateTimeField(null=True, blank=True)   # set on deliver
    received_by = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

class DeliveryNoteItem(models.Model):
    delivery_note = models.ForeignKey(DeliveryNote, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()                      # no prices, by design
```

- Migration: `python manage.py makemigrations` → `0034_...`; then `migrate`.
- Numbering reuses `DocumentCounter.next_number("DN")` from Plan 1 → `DN-2026-0001`.

## 3. API contract (backend ↔ frontend)

Session auth + CSRF as usual. Item payloads contain **no price fields**.

### Endpoints
- `GET /api/delivery-notes/` — params `page`, `customer` (via `sales_order__customer_profile__name__icontains`), `status`, `date_from`, `date_to` (on `created_at`). Same pagination envelope as quotes/sales orders.
  ```json
  { "results": [{ "id": 1, "delivery_number": "DN-2026-0001",
                  "sales_order": {"id": 1, "order_number": "SO-2026-0001"},
                  "customer": {"id": 2, "name": "Acme", "phone": ""},
                  "status": "pending", "delivery_date": null, "created_at": "..." }],
    "count": 1, "page": 1, "num_pages": 1, "page_size": 10,
    "has_next": false, "has_previous": false, "start_index": 1, "end_index": 1,
    "customer": "", "status": "", "date_from": "", "date_to": "" }
  ```
- `GET /api/delivery-notes/<id>/` →
  ```json
  { "id": 1, "delivery_number": "DN-2026-0001",
    "sales_order": {"id": 1, "order_number": "SO-2026-0001"},
    "customer": {"id": 2, "name": "Acme", "phone": ""},
    "company": {"id": 1, "name": "...", "email": "", "phone": "", "tax_code": "", "city": "", "full_address": ""},
    "status": "pending", "delivery_date": null, "received_by": "",
    "created_at": "...",
    "items": [{ "id": 1, "product": {"id": 5, "name": "Widget", "model_number": "W-1", "manfacturer": "ACME"},
                "quantity": 2 }] }
  ```
  (`company` comes from `sales_order.company_profile` — may be `null`.)
- `POST /api/sales-orders/<id>/create-delivery-note/` → `201` note detail; `400 {"detail": ...}` if the SO does not exist (404) — no other guards in v1 (multiple notes allowed, any SO status).
- `POST /api/delivery-notes/<id>/deliver/` — body `{ "received_by": "Jane Doe" }` (`received_by` optional, trimmed, max 100). Sets `status="delivered"`, `delivery_date=now`, stores `received_by` → `200` detail. Returns 404 for nonexistent note (from `get_object_or_404`). Returns `400 {"detail": "Delivery note already delivered."}` only for already-delivered notes.
- No PUT/PATCH/DELETE on `/api/delivery-notes/*` (405).

### Plan-1 payload extension (small backend task here)
- `GET /api/sales-orders/<id>/` gains `"delivery_notes": [{ "id": 1, "delivery_number": "DN-2026-0001", "status": "pending" }]` so the SO page can link its notes.

## 4. Backend agent tasks

- [ ] **B1 — Models + migration.** Add `DeliveryNote`, `DeliveryNoteItem` per §2; `makemigrations` + `migrate`.
- [ ] **B2 — Views.** New `backend/views/api_delivery_note_views.py` (same style as `api_sales_order_views.py`):
  - payload builders; note how items intentionally omit prices;
  - `DeliveryNoteListView.get` (filters incl. customer via SO join, paginator);
  - `DeliveryNoteDetailView.get`;
  - `SalesOrderCreateDeliveryNoteView.post` — inside `transaction.atomic()`: `DocumentCounter.next_number("DN")`, create note, `bulk_create` items copying `product` + `quantity` from SO items; return 201;
  - `DeliveryNoteDeliverView.post` — guards + status/date/received_by update per §3.
- [ ] **B3 — SO payload extension.** Add `delivery_notes` brief list to the sales-order detail payload (Plan 1 §3 file: `api_sales_order_views.py`).
- [ ] **B4 — URLs.** Include `api_delivery_note_views.urlpatterns` in `backend/urls.py`.
- [ ] **B5 — Admin.** Register `DeliveryNote` with items inline; list_display number/SO/status/delivery_date.
- [ ] **B6 — Tests** (append a `DeliveryNoteTests` class to `backend/tests_sales_docs.py`):
  - create from SO → 201, `DN-YYYY-NNNN` format, items carry quantities only (assert no `unit_price`/`total_price` keys in payload);
  - multiple notes per SO allowed;
  - deliver with `received_by` → 200, status/date/name set; second deliver → 400;
  - list filter by status and customer works;
  - unauthenticated POST → 403.
- [ ] **B7 — AGENTS.md.** Add Delivery Note line to the sales-docs section (endpoint map + "items are price-free by design").

**Backend done when:** `python manage.py test` green; contract verified against dev server.

## 5. Frontend agent tasks

- [ ] **F1 — API client.** `frontend/src/api/deliveryNotes.ts`: `DeliveryNoteListItem`, `DeliveryNoteDetail` (items have `product` + `quantity` only — type it so prices can't sneak in), `fetchDeliveryNotes`, `fetchDeliveryNote`, `createDeliveryNote(salesOrderId)`, `deliverDeliveryNote(id, receivedBy?)`.
- [ ] **F2 — Pages.**
  - `pages/DeliveryNotesPage.tsx` — paginated table (delivery number, linked SO link, customer, created date, delivery date, status badge Pending/Delivered), filters: customer + status + date range. Reuse Plan 1 list-page patterns.
  - `pages/DeliveryNoteDetailPage.tsx` — header with status badge; linked-SO chip; items table with columns `# / Item / Model / Qty` (no price columns); "Mark as Delivered" button (when `pending`) opening a small dialog with an optional "Received by" text input (build on `ConfirmDialog` or a minimal modal) → `deliverDeliveryNote` → refetch; when delivered, show "Delivered on {date} — received by {name}".
- [ ] **F3 — Sales Order page integration.** On `SalesOrderDetailPage`: "Create Delivery Note" button → `createDeliveryNote` → navigate to the new note; render the `delivery_notes` list (link chips with status).
- [ ] **F4 — Print.** `DeliveryNotePrintDocument` adapter over Plan 1's generic `PrintDocument`: title "DELIVERY NOTE", `showPrices={false}` (drops Unit Price/Total columns), `totals={null}`, and an `extraSection` signature block — three ruled lines: **Received by / Signature / Date**. New `pages/DeliveryNotePrintPage.tsx` (same fetch pattern as other print pages, reuse `quote-print.css`).
- [ ] **F5 — Routes & nav.** `App.tsx`: `/delivery-notes/`, `/delivery-notes/:id/`, `/delivery-notes/:id/print/` (print outside `AppLayout`). `AppLayout.tsx` NAV: add "Delivery Notes" after "Sales Orders".
- [ ] **F6 — Checks.** `npm run build && npm run lint`; smoke: SO → create note → deliver with name → print shows no prices and a signature block.

**Frontend done when:** build + lint pass; full flow works against the dev backend.

## 6. Sequencing & handoff

1. Requires Plan 1 merged (backend models + frontend `PrintDocument`).
2. Parallel work against §3; the only cross-plan touchpoint is the SO detail payload extension (backend B3) which frontend F3 consumes — it's specified above, so no coordination beyond the contract.
3. Plan 3 (Invoice) links optionally to Delivery Notes; its backend can start once this plan's backend merges.

## 7. Acceptance criteria

- [ ] `DN-YYYY-NNNN` created from an SO copies items + quantities only; no price data in DB rows, API payloads, UI, or print.
- [ ] `pending → delivered` via the deliver action records `delivery_date` and `received_by`; re-delivering returns 400.
- [ ] Concurrent deliver requests result in exactly one 200 and one 400 (conditional update).
- [ ] List/detail show status and the linked Sales Order; SO page lists its notes.
- [ ] Print uses the shared layout with no price columns and a signature block.
- [ ] `python manage.py test`, `npm run build`, `npm run lint` pass; AGENTS.md updated.
