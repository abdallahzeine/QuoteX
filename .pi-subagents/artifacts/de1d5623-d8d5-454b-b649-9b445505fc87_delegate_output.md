Implemented the frontend direct-printing layer per spec.

### Public exports

- `frontend/src/api/printPresets.ts`
  - Types: `DocumentType`, `PrintPresetConfig`, `PrintPresetSection`, `PrintPresetField`, `PrintPresetItemColumn`, `PrintPresetCustomBlock`, `PrintPresetPayload`, `PrintPresetSelection`, `PrintPresetListResponse`
  - API functions: `fetchPrintPresets`, `createPrintPreset`, `fetchPrintPreset`, `updatePrintPreset`, `deletePrintPreset`, `duplicatePrintPreset`, `activatePrintPreset`, `useDefaultPreset`, `resetToFactoryPreset`, `fetchFactoryDefault`
- `frontend/src/features/print/hooks/useCompany.ts`
  - `useCompany`
- `frontend/src/features/print/hooks/usePrintConfig.ts`
  - `usePrintConfig`
- `frontend/src/features/print/components/PrintPortal.tsx`
  - `PrintPortal`
- `frontend/src/features/print/components/PrintButton.tsx`
  - `PrintButton`
- `frontend/src/features/print/components/PrintDocument.tsx`
  - `PrintDocument`
  - `PrintDocumentProps`
  - `PrintViewModel`
  - `PrintDocumentItem`
  - Supporting company/customer/totals types
- Thin converters:
  - `QuotePrintDocument({ quote, company, config })`
  - `SalesOrderPrintDocument({ order, company, config })`
  - `DeliveryNotePrintDocument({ note, company, config })`
  - `InvoicePrintDocument({ invoice, company, config })`
- Print stylesheet:
  - `frontend/src/features/print/print.css`

### Validation

- `npm run lint` — passed with zero errors.
- `npm run build` — passed with zero TypeScript/build errors.
- Build emitted only the existing large-chunk warning.
- No frontend tests were added, as requested; Agent 3 owns the test runner.
- Verified the config resolution path: no active preset uses `factory_default`; an active preset uses its `config`.

### Files created/modified/deleted

Created:
- `frontend/src/api/printPresets.ts`
- `frontend/src/features/print/components/PrintButton.tsx`
- `frontend/src/features/print/components/PrintPortal.tsx`
- `frontend/src/features/print/hooks/useCompany.ts`
- `frontend/src/features/print/hooks/usePrintConfig.ts`
- `frontend/src/features/print/print.css`

Modified:
- `frontend/src/api/deliveryNotes.ts`
- `frontend/src/features/print/components/PrintDocument.tsx`
- `frontend/src/features/quotes/components/QuotePrintDocument.tsx`
- `frontend/src/features/sales-orders/components/SalesOrderPrintDocument.tsx`
- `frontend/src/features/delivery-notes/components/DeliveryNotePrintDocument.tsx`
- `frontend/src/features/invoices/components/InvoicePrintDocument.tsx`
- `frontend/src/pages/QuoteDetailPage.tsx`
- `frontend/src/pages/SalesOrderDetailPage.tsx`
- `frontend/src/pages/DeliveryNoteDetailPage.tsx`
- `frontend/src/pages/InvoiceDetailPage.tsx`
- `frontend/src/pages/QuoteFormPage.tsx`
- `frontend/src/pages/QuotePrintPage.tsx`
- `frontend/src/pages/SalesOrderPrintPage.tsx`
- `frontend/src/pages/DeliveryNotePrintPage.tsx`
- `frontend/src/pages/InvoicePrintPage.tsx`

Deleted:
- `frontend/src/pages/quote-print.css`

The old `/print/` routes and all four `*PrintPage.tsx` files still exist and build. The existing “Print Preview” links remain on all detail pages; Agent 3 will remove them during cleanup.

The CSS import uses `../features/print/print.css` from `src/pages`, which is the correct relative path for the current project layout.