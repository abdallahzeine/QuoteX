Implemented the frontend print-template settings feature and cleanup.

### Implemented

- Added `/settings/print-templates/` inside the authenticated `AppLayout`.
- Added **Print Templates** navigation entry.
- Added `PrintTemplatesPage` with:
  - Quote, Sales Order, Delivery Note, and Invoice tabs.
  - Factory default and user preset selector.
  - New, Save, Save as new, Duplicate, Activate, Use Factory Default, Reset to original, and Delete operations.
  - Factory Default read-only behavior.
  - Section visibility, labels, and ordering controls.
  - Field visibility and label controls.
  - Item-column visibility, labels, and ordering controls.
  - Custom text blocks with placement, ordering, deletion, and client limits.
  - Immediate live A4 preview using `<PrintDocument config={draft} model={sampleModel} />`.
- Added realistic per-document sample models in `frontend/src/features/print/samples.ts`.
- Added Vitest, jsdom, Testing Library, user-event, and jest-dom setup.
- Added 13 passing tests covering all 12 required behavior groups.
- Removed all four standalone print routes, four legacy `*PrintPage.tsx` files, and all “Print Preview” links.

### Validation

- `python manage.py test`
  - `Ran 71 tests`
  - `OK`
- `npm run lint`
  - Passed with zero errors.
- `npm run build`
  - `✓ built`
  - Only existing non-blocking chunk-size warnings.
- `npm test`
  - `Test Files 1 passed`
  - `Tests 13 passed`

Cleanup grep proof:

```text
--- dangling print routes/pages/links ---
no matches
--- deleted print page files ---
```

No staged files were created.

### Files created or modified

- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/vitest.config.ts`
- `frontend/src/test/setup.ts`
- `frontend/src/App.tsx`
- `frontend/src/components/layout/AppLayout.tsx`
- `frontend/src/pages/PrintTemplatesPage.tsx`
- `frontend/src/pages/QuoteDetailPage.tsx`
- `frontend/src/pages/SalesOrderDetailPage.tsx`
- `frontend/src/pages/DeliveryNoteDetailPage.tsx`
- `frontend/src/pages/InvoiceDetailPage.tsx`
- `frontend/src/features/print/samples.ts`
- `frontend/src/features/print/PrintLayer.test.tsx`

Deleted:

- `frontend/src/pages/QuotePrintPage.tsx`
- `frontend/src/pages/SalesOrderPrintPage.tsx`
- `frontend/src/pages/DeliveryNotePrintPage.tsx`
- `frontend/src/pages/InvoicePrintPage.tsx`

No verified Agent 2 print-layer public signatures were changed, and no backend files were modified.