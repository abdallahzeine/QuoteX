# Frontend features (`frontend/src/features/`)

Documentation of all 50 files in `frontend/src/features/` as of 2026-11-10: 10 feature modules, 41 `.tsx` components, 6 `.ts` modules (helpers and hooks), 2 test files, and 1 stylesheet. The session git status snapshot lists no changes under `features/`.

**Conventions**
- Paths such as `quotes/components/QuoteTable.tsx:31` are relative to `frontend/src/features/`. Paths outside `features/` are relative to `frontend/src/` (for example `pages/QuoteDetailPage.tsx:199`).
- `api/`, `pages/`, `components/ui/` and `shared/` are referenced, not documented.
- Modals are native `<dialog>` elements. An `open` prop drives `showModal()` and `close()` in an effect.
- Most components are presentational: they take data and callbacks as props. Pages own mutations and most state. Components render `Link`s but none calls `navigate`. Exceptions are listed in section 1.3.

**Key takeaways**
- Feature code never creates document numbers, applies discounts, computes tax or changes statuses. It only displays values from the API. Status changes, conversions and totals computation live in `pages/` and `api/`.
- Inside `features/`, the only money math is the line total (`quotes/components/QuoteItemsEditor.tsx:64`) and the product profit calculation (`products/components/ProductFormFields.tsx:12-16`), plus display-only formatting. The quote form page computes the live subtotal, tax and grand total (`pages/QuoteFormPage.tsx:179-187`).
- Printing uses one shared renderer (`print/`) fed by four small mappers, with one template per document type from the backend.
- Known problem areas: company `terms` cannot be edited in the UI, date-only strings can display one day early, the dashboard's Plotly script loads from a CDN with no error handling, and client-side legal text is hard-coded in two print documents (section 14).

---

## 1. Architecture overview

### 1.1 Module map

| Module | Purpose | Files |
|---|---|---|
| `quotes` | Quote list, quote form pieces (customer, tax, company, line items), quote detail, product and customer pickers | 10 tsx, `quoteLineItem.ts` |
| `sales-orders` | Sales order list and detail, status badge, print mapper | 6 tsx |
| `customers` | Customer table, profile follow-up tasks, related documents, create/edit dialog, customer filter picker | 5 tsx, 1 test |
| `companies` | Company card grid, filters, create/edit dialog, form helper | 4 tsx, `companyForm.ts` |
| `dashboard` | KPI card, chart panel, quick action card, Plotly loader hook | 3 tsx, `usePlotlyCharts.ts` |
| `taxes` | Tax profile table and dialog | 3 tsx |
| `products` | Product table, read-only detail view, form fields with live profit | 3 tsx |
| `delivery-notes` | Delivery note print mapper and status badge | 2 tsx |
| `invoices` | Invoice print mapper and status badge | 2 tsx |
| `print` | Shared print renderer, print button, print portal, two hooks, sample data, print stylesheet, tests | 3 tsx, `useCompany.ts`, `usePrintConfig.ts`, `samples.ts`, `print.css`, 1 test |

### 1.2 Consumers (where each module is imported from)

| Module | Imported by |
|---|---|
| quotes | `pages/QuotesPage.tsx` (QuoteFilters, QuoteTable); `pages/QuoteFormPage.tsx` (CustomerSelectModal, ProductSelectModal, QuoteFormMeta, QuoteItemsEditor, quoteLineItem); `pages/QuoteDetailPage.tsx` (QuoteDetailItems, QuoteParties, QuoteProfitSummary, QuotePrintDocument) |
| sales-orders | `pages/SalesOrdersPage.tsx` (SalesOrderFilters, SalesOrderTable); `pages/SalesOrderDetailPage.tsx` (SalesOrderDetailItems, SalesOrderParties, SalesOrderPrintDocument, SalesOrderStatusBadge) |
| customers | `pages/CustomersPage.tsx` (CustomerFormDialog, CustomerTable); `pages/CustomerDetailPage.tsx` (CustomerActions, CustomerDocuments, CustomerFormDialog); `pages/QuoteFormPage.tsx` (CustomerFormDialog); `pages/DeliveryNotesPage.tsx` and `pages/InvoicesPage.tsx` (CustomerFilterPicker). Also used inside `quotes/` and `sales-orders/` filter bars. |
| companies | `pages/CompaniesPage.tsx` (CompanyFilters, CompanyFormDialog, CompanyGrid, companyForm); `pages/QuoteFormPage.tsx` (CompanyFormDialog, companyForm) |
| dashboard | `pages/DashboardPage.tsx` (ChartPanel, MetricCard, QuickActionCard, usePlotlyCharts) |
| taxes | `pages/TaxesPage.tsx` (TaxFormDialog, TaxTable); `pages/QuoteFormPage.tsx` (TaxFormDialog) |
| products | `pages/ProductsPage.tsx` (ProductTable); `pages/ProductFormPage.tsx` (ProductFormFields); `pages/ProductDetailPage.tsx` (ProductDetailView) |
| delivery-notes | `pages/DeliveryNoteDetailPage.tsx` (DeliveryNotePrintDocument, DeliveryNoteStatusBadge, print hooks and components); `pages/DeliveryNotesPage.tsx` (DeliveryNoteStatusBadge) |
| invoices | `pages/InvoiceDetailPage.tsx` (InvoicePrintDocument, InvoiceStatusBadge, print hooks and components); `pages/InvoicesPage.tsx` (InvoiceStatusBadge) |
| print | All four detail pages (`PrintButton`, `PrintPortal`, `useCompany`, `usePrintConfig`); `pages/PrintTemplatesPage.tsx` (`PrintDocument`, `samples.ts`) |

Every component is reachable from a page, either directly or through another feature component. Examples of indirect use: `CompanyCard` through `CompanyGrid`, `TaxFormFields` through `TaxFormDialog`, `SalesOrderStatusBadge` through `SalesOrderTable`, and `quoteLineItem.ts` (types and `newQuoteLine`) through `QuoteItemsEditor`.

### 1.3 Stateful exceptions

Most components hold no state. These do hold state, fetch data, or touch the DOM beyond their own markup:

- `customers/components/CustomerActions.tsx`: owns the follow-up list and calls the customer action API directly.
- `quotes/components/CustomerSelectModal.tsx`, `quotes/components/ProductSelectModal.tsx`, `customers/components/CustomerFilterPicker.tsx`: each fetches search results with a 300 ms debounce.
- `print/hooks/useCompany.ts`, `print/hooks/usePrintConfig.ts`: fetch company and template data.
- `dashboard/components/usePlotlyCharts.ts`: injects a script tag for Plotly.
- `print/components/PrintPortal.tsx`: creates a `div.print-portal`, appends it to `document.body` (L24-30), and portals its children into it (L45). It removes the element on unmount (L36-42).
- `products/components/ProductTable.tsx`: sets the select-all checkbox's `indeterminate` property through a ref callback (L40-42).
- `quotes/components/QuoteItemsEditor.tsx`: holds drag-and-drop indices.
- `customers/components/CustomerDocuments.tsx`: holds the active filter.
- The two quote pickers (`CustomerSelectModal`, `ProductSelectModal`) keep `session` and `wasOpen` state so the body remounts on each open. The form dialogs (`CustomerFormDialog`, `CompanyFormDialog`, `TaxFormDialog`) only sync `showModal()` and `close()` with their `open` prop.

### 1.4 Every API call made from `features/`

| Call | Location | Trigger |
|---|---|---|
| `searchQuoteCustomers(search)` | `quotes/components/CustomerSelectModal.tsx:101`; `customers/components/CustomerFilterPicker.tsx:151` | Search text, debounced 300 ms |
| `searchQuoteProducts({ search?, manufacturer? })` | `quotes/components/ProductSelectModal.tsx:108` | Search text (debounced) or manufacturer change (immediate) |
| `createCustomerAction(customerId, { title, due_date })` | `customers/components/CustomerActions.tsx:70` | "Add" button |
| `updateCustomerAction(customerId, id, { title, note, due_date, done })` | `customers/components/CustomerActions.tsx:107` | Save in inline edit |
| `updateCustomerAction(customerId, id, { done })` | `customers/components/CustomerActions.tsx:134` | Completion checkbox (optimistic) |
| `deleteCustomerAction(customerId, id)` | `customers/components/CustomerActions.tsx:154` | Confirm in `ConfirmDialog` |
| `getCompany(id)` | `print/hooks/useCompany.ts:39` | Hook, when a company id is given |
| `fetchPrintTemplate(documentType)` | `print/hooks/usePrintConfig.ts:38` | Hook, when a document type is given |
| Script load `https://cdn.plot.ly/plotly-2.35.2.min.js` | `dashboard/components/usePlotlyCharts.ts:14, 37-38` | First dashboard data render |

All other feature components receive data as props. Mutations for quotes, sales orders, invoices, delivery notes, companies, taxes and products happen in pages (see section 12).

---

## 2. Quotes (`quotes/`)

### Purpose and workflow
- **List**: `pages/QuotesPage.tsx` renders `QuoteFilters` (customer, date range, applied-filter chips) above `QuoteTable`. Rows link to detail and edit. Delete is raised through `onDelete`.
- **Create and edit**: `pages/QuoteFormPage.tsx` composes `QuoteFormMeta` (customer, tax profile, company), `QuoteItemsEditor` (line items and a totals preview), and two pickers (`CustomerSelectModal`, `ProductSelectModal`). Inline "+ New" buttons open customer, company and tax dialogs from their own modules.
- **Detail**: `pages/QuoteDetailPage.tsx` composes `QuoteParties`, `QuoteDetailItems`, `QuoteProfitSummary` and `QuotePrintDocument`. Accept, unaccept and convert actions (`acceptQuote`, `convertQuoteToSalesOrder`, `convertQuoteToDeliveryNote`, `convertQuoteToInvoice`) are in that page (`pages/QuoteDetailPage.tsx:88-126`).
- Quote numbers are database ids, shown as `#id` (`QuoteTable.tsx:83`) and printed as `quote.id` (`QuotePrintDocument.tsx:16`). The frontend does not generate them.

### Components

#### QuoteTable: `quotes/components/QuoteTable.tsx:17`

| Prop | Type | Required |
|---|---|---|
| `results` | `QuoteListItem[]` | yes |
| `loading` | `boolean` | yes |
| `hasData` | `boolean` | yes |
| `hasFilters` | `boolean` | yes |
| `busy` | `boolean` | yes |
| `onDelete` | `(quote: QuoteListItem) => void` | yes |

- State, effects, API: none.
- Events: `onDelete(quote)` on the Delete button (L126).
- UI:
  - Header count `N Quotes` (L31).
  - Spinner row while `loading && !hasData` (L49-54).
  - Empty state text depends on `hasFilters` (L61-63). The "Create Quote" link to `/quotes/add/` appears only without filters (L65-72).
  - Customer name (truncated) and phone (L85-91). Date from `quote_date` (L95). Total is a literal `$` followed by `formatMoney(total)` (L100).
  - Status: `accepted` shows "Accepted" (success). Any other value shows "Active" (info) (L104-107).
  - Row actions: View `/quotes/:id/`, Edit `/quotes/:id/edit/`, and Delete (disabled while `busy`) (L109-131). They are hidden until hover or focus, and always visible below the `md` breakpoint.

#### QuoteFilters: `quotes/components/QuoteFilters.tsx:22`

| Prop | Type | Required |
|---|---|---|
| `customer` | `string` | yes |
| `dateFrom` | `string` | yes |
| `dateTo` | `string` | yes |
| `applied` | `{ customer: string; date_from: string; date_to: string }` (local type, L4-8) | yes |
| `onCustomerChange` | `(value: string) => void` | yes |
| `onDateFromChange` | `(value: string) => void` | yes |
| `onDateToChange` | `(value: string) => void` | yes |
| `onApply` | `() => void` | yes |
| `onClear` | `() => void` | yes |

- State, effects, API: none. Draft values come from props; `applied` is shown separately.
- Events: `onCustomerChange` via `CustomerFilterPicker` (L43); `onDateFromChange` (L53); `onDateToChange` (L65); `onApply` on "Filter" (L72); `onClear` on "Clear" (L79) and "Clear All" (L92).
- UI: Draft inputs do not filter until "Filter" is pressed. `hasFilters` is true when any applied value is set (L33). The chip row (L88-114) shows "Customer: ...", "From: ..." and "To: ...".

#### QuoteFormMeta: `quotes/components/QuoteFormMeta.tsx:22`

| Prop | Type | Required |
|---|---|---|
| `customerLabel` | `string` | yes |
| `taxProfileId` | `string` | yes |
| `companyId` | `string` | yes |
| `options` | `QuoteFormOptions` or `null` | yes |
| `companyFallback` | `{ id; name; city }` or `null` | no (default `null`) |
| `taxFallback` | `{ id; name; percentage }` or `null` | no (default `null`) |
| `onCustomerClick` | `() => void` | yes |
| `onTaxProfileChange` | `(value: string) => void` | yes |
| `onCompanyChange` | `(value: string) => void` | yes |
| `onCreateCustomer` | `() => void` | yes |
| `onCreateTax` | `() => void` | yes |
| `onCreateCompany` | `() => void` | yes |

- State: none (fully controlled). Effects: none. API: none.
- Derived values: `taxMissing` (L38-42) and `companyMissing` (L43-47) are true when the selected id is absent from `options` but matches the fallback. The fallback is then rendered as an extra option, so the current selection still shows.
- Events: `onCustomerClick` (L73), `onCreateCustomer` (L56), `onTaxProfileChange` (L91), `onCreateTax` (L81), `onCompanyChange` (L132), `onCreateCompany` (L118).
- UI:
  - Customer: read-only input that opens the picker (L67-75). The asterisk is visual only (L64).
  - Tax profile: first option "No Tax (0%)" with value `""` (L94). Other options show `name (percentage%)` (L100-104). Optional, no asterisk.
  - Company: placeholder "Choose a company..." (L135). Options append `(city)` when set (L145). Required asterisk (L126). Full width at `md` (L113).
  - This component performs no validation.

#### QuoteItemsEditor: `quotes/components/QuoteItemsEditor.tsx:22`

| Prop | Type | Required |
|---|---|---|
| `items` | `QuoteLineItem[]` | yes |
| `preview` | `{ subtotal: number; taxAmount: number; total: number }` (local type, L6-10) | yes |
| `onUpdate` | `(key: string, patch: Partial<QuoteLineItem>) => void` | yes |
| `onSelectProduct` | `(key: string) => void` | yes |
| `onRequestRemove` | `(key: string) => void` | yes |
| `onReorder` | `(fromIndex: number, toIndex: number) => void` | yes |
| `onAdd` | `() => void` | yes |

- State: `dragIndex` and `overIndex`, both `number | null` (L31-32).
- Effects: none. API: none.
- Events:
  - `onUpdate(key, { unitPrice })` (L132), `{ costPrice }` (L146), `{ quantity }` (L161).
  - `onSelectProduct(key)` on the product field (L111).
  - `onRequestRemove(key)` (L177).
  - `onReorder(from, to)` on drop when the indices differ (L49).
  - `onAdd()` (L195).
- UI:
  - Each row: drag handle (L85-97); read-only product field that opens the picker, with a "Model: ..." caption (L105-118); Sales Price, `step="0.01"`, `min="0"` (L126-134); Cost Price, optional (L140-148); Qty, `min="1"` and no `step` (L156-164); Line Total (L165-172); Remove "✕" shown only when `items.length > 1` (L173-185).
  - Drag feedback: the dragged row dims (L76-77); the drop target shows a dashed border (L78-79). Handlers are at L34-57.
  - Footer: "Add Another Product" (L193-199) and three totals (Subtotal, Tax Amount, Grand Total) from `preview` (L200-213).
  - React keys come from `QuoteLineItem.key`.

#### CustomerSelectModal: `quotes/components/CustomerSelectModal.tsx:12` (default export)

| Prop | Type | Required |
|---|---|---|
| `open` | `boolean` | yes |
| `onClose` | `() => void` | yes |
| `onSelect` | `(customer: QuoteCustomer) => void` | yes |
| `onCreateNew` | `() => void` | no |

- State: outer `session` and `wasOpen` (L14-15). Each change of `open` from false to true increments `session` (L17-20). The body is keyed by `session` (L47), so search text resets on every open.
  - Body state: `search` (L71), `debounced` (L72), `fetched: { key, results, error } | null` (L73-77).
- Effects: `showModal()`/`close()` sync (L22-30); toast on error (L85-87); 300 ms debounce (L89-92); focus after 50 ms (L94-97); fetch on `debounced` with a cancel flag (L99-113).
- API: `searchQuoteCustomers(debounced)` (L101).
- Events: `onSelect(c)` followed by close (L171-174); "+ New Customer" closes the modal, then calls `onCreateNew` (L124-129); `onClose` when the dialog's close event fires while `open` (L41-43).
- UI: `loading`, `results` and `error` are derived only when `fetched.key === debounced` (L81-83), so results for an earlier query are never shown. Spinner while loading (L160-163). "No customers found." (L165).

#### ProductSelectModal: `quotes/components/ProductSelectModal.tsx:12` (default export)

| Prop | Type | Required |
|---|---|---|
| `open` | `boolean` | yes |
| `manufacturers` | `string[]` | yes |
| `onClose` | `() => void` | yes |
| `onSelect` | `(product: QuoteProduct) => void` | yes |

- State: outer `session` and `wasOpen` (L19-25). Body: `search`, `debounced`, `manufacturer` (L76-78); `fetched` keyed by `queryKey = debounced + "\0" + manufacturer` (L79-90, key at L87).
- Effects: sync (L27-35); toast (L92-94); debounce (L96-99); focus (L101-104); fetch (L106-125) with a cancel flag.
- API: `searchQuoteProducts({ search: debounced || undefined, manufacturer: manufacturer || undefined })` (L108-111).
- Events: `onSelect(p)` followed by close (L185-188).
- UI:
  - Search placeholder "Search name or model..." (L153). Manufacturer select with "All Manufacturers" plus the `manufacturers` prop (L159-171).
  - Changing the manufacturer refetches at once, because it is part of the effect dependencies. Only typed text is debounced.
  - Rows show name, model (or "—"), manufacturer (`p.manfacturer`, L196) and price (L200).

#### QuoteParties: `quotes/components/QuoteParties.tsx:7`
- Props: `quote: QuoteDetail` (required). State, effects, API: none.
- "From": company name, full address, email, phone and "Tax ID: ..." (L13-19). Without a company: "No Company Selected" and "Edit this quote to select a company" (L21-24).
- "To": customer name and phone (L30-31).

#### QuoteDetailItems: `quotes/components/QuoteDetailItems.tsx:8`
- Props: `quote: QuoteDetail` (required). No state, effects or API. No client math.
- Columns: Product (name, model or "—") (L29-35); Unit Price; Cost; Quantity; Profit (`item_profit` and `item_profit_margin`%, L44-51); Total (`total_price`, L52-54).
- Footer (L58-90): Subtotal; Total Cost (`total_cost`); Gross Profit (`total_profit`); Tax label `Tax (tax_display_name) (effective_tax_rate_percentage%)` (L77-80); tax amount; Total.

#### QuoteProfitSummary: `quotes/components/QuoteProfitSummary.tsx:8`
- Props: `quote: QuoteDetail` (required). Three cards (L11-31): Total Profit (`total_profit`), Total Cost (`total_cost`), Profit Margin (`profit_margin_percentage` with `%`). No state, effects or API.

#### QuotePrintDocument: `quotes/components/QuotePrintDocument.tsx:12`
- Props: `quote: QuoteDetail`, `company: Company | null`, `config: PrintPresetConfig` (all required).
- Builds a `PrintViewModel` and renders `PrintDocument`. Details in section 11.4.

### Hooks
None in `quotes/`.

### Business logic (client side)
- Line total (display only): `(parseFloat(unitPrice) || 0) * (parseInt(quantity, 10) || 0)` (`QuoteItemsEditor.tsx:64`).
- Totals preview (subtotal, tax, grand total): received as the `preview` prop (`QuoteItemsEditor.tsx:14, 200-213`). The computation is in the page that renders the editor (`pages/QuoteFormPage.tsx:179-187`), not in this folder.
- New line defaults: quantity `"1"`, blank prices, `productId: null`, and a key of `Date.now()` plus a random suffix (`quoteLineItem.ts:11-21`). `productId` is set here but no component in `features/` reads it.
- Remove is hidden with one line (`QuoteItemsEditor.tsx:174`), so the UI keeps at least one line. The API is not checked here.
- Status label: `accepted` versus Active (`QuoteTable.tsx:104-107`).
- Tax and company selections keep a fallback option when they fall out of the options list (`QuoteFormMeta.tsx:38-47`).
- Not implemented here: discounts, numbering, accept or convert transitions, tax computation.

---

## 3. Sales orders (`sales-orders/`)

### Purpose and workflow
A sales order is created from a quote by a page action (`convertQuoteToSalesOrder`, `pages/QuoteDetailPage.tsx:118`). This module shows the sales order list (filtered by status), the detail (parties and a "Locked" item table), a status badge, and the print document. Fulfill and unfulfill, and creating a delivery note or invoice, are in `pages/SalesOrderDetailPage.tsx` (`fulfillSalesOrder` L80, `createDeliveryNote` L124, `createInvoiceFromSalesOrder` L137).

### Components

#### SalesOrderTable: `sales-orders/components/SalesOrderTable.tsx:14`
- Props: `results: SalesOrderListItem[]`, `loading`, `hasData`, `hasFilters` (all required). No callbacks.
- Header "N Sales Orders" (L21).
- Empty copy: "No sales orders match the current filters." or "Convert an accepted quote from its detail page to create a sales order." (L51-54).
- Columns: Order # link to `/sales-orders/:id/` using `order_number` (L66-71); Quote link `#id` to `/quotes/:id/` (L74-79); customer name and phone (L81-88); `formatDate(created_at)` (L91); total as `$` plus `formatMoney` (L96); status badge (L100); View link (L104-109).

#### SalesOrderFilters: `sales-orders/components/SalesOrderFilters.tsx:25`
- Props: `customer`, `status`, `dateFrom`, `dateTo` (strings); `applied: { customer, status, date_from, date_to }` (local type, L4-9); `onCustomerChange`, `onStatusChange`, `onDateFromChange`, `onDateToChange`, `onApply`, `onClear` (all required).
- State, effects, API: none.
- Status options: "All Statuses" (empty value), `confirmed`, `fulfilled` (L60-62).
- Applied chips: status shows "Fulfilled" when `fulfilled`, otherwise "Confirmed" (L122-126).

#### SalesOrderParties: `sales-orders/components/SalesOrderParties.tsx:7`
- Props: `order: SalesOrderDetail` (required). "From": company, or "No Company Recorded" with "The source quote had no company selected" (L22-24). "To": customer name and phone (L32-33).

#### SalesOrderDetailItems: `sales-orders/components/SalesOrderDetailItems.tsx:8`
- Props: `order: SalesOrderDetail` (required). No state, effects or API.
- "Locked" pill with a lock icon (L11-28). This is presentational; nothing in this file enforces locking.
- Columns: Product, Quantity, Unit Price, Total (L34-37, L48-65). No cost or profit columns, unlike `QuoteDetailItems`.
- Empty row "No items on this sales order." (L41-46).
- Footer: Subtotal; Tax from `tax_display_name` and `effective_tax_rate_percentage` (L77-83); Total (L84-87).

#### SalesOrderStatusBadge: `sales-orders/components/SalesOrderStatusBadge.tsx:3`
- Props: `status: string` (required). `fulfilled` shows "Fulfilled" (success). Any other value shows "Confirmed" (info) (L4-9).

#### SalesOrderPrintDocument: `sales-orders/components/SalesOrderPrintDocument.tsx:12`
- Props: `order: SalesOrderDetail`, `company: Company | null`, `config: PrintPresetConfig` (all required). Mapping in section 11.4.

### Hooks
None.

### Business logic (client side)
- Status label mapping (`SalesOrderStatusBadge.tsx:4-9`).
- Print reference `Quote #<quote.id>` (`SalesOrderPrintDocument.tsx:18`).
- Print terms are the company terms only (`SalesOrderPrintDocument.tsx:43`). No hard-coded text.
- Order numbers come from the API (`order_number`).
- Not implemented here: fulfill and unfulfill, creating delivery notes or invoices.

---

## 4. Customers (`customers/`)

### Purpose and workflow
- **Master list** (`pages/CustomersPage.tsx`): `CustomerTable` with sort headers on name and phone, row actions, and an add button.
- **Profile** (`pages/CustomerDetailPage.tsx`): `CustomerActions` (follow-up tasks with due dates) and `CustomerDocuments` (every related quote, sales order, delivery note and invoice in one table).
- **Create and edit**: `CustomerFormDialog`, submitted through the page's `onSubmit`.
- **Filter**: `CustomerFilterPicker` is the customer filter control on the quote, sales order, invoice and delivery note lists. It passes the customer name, not an id (`CustomerFilterPicker.tsx:220`).

### Components

#### CustomerTable: `customers/components/CustomerTable.tsx:58`

| Prop | Type | Required |
|---|---|---|
| `customers` | `Customer[]` | yes |
| `loading` | `boolean` | yes |
| `search` | `string` | yes |
| `deletingId` | `number` or `null` | yes |
| `ordering` | `string` | yes |
| `onSort` | `(key: 'name' or 'phone') => void` | yes |
| `onEdit` | `(customer: Customer) => void` | yes |
| `onDelete` | `(customer: Customer) => void` | yes |
| `onAdd` | `() => void` | yes |

- State, effects, API: none.
- `SortHeader` (L19-56): a column is active when `ordering` with the leading `-` removed equals its key (L30). A leading `-` shows the descending arrow (L31). The component emits `onSort(key)` only. Toggle logic is in the page.
- Empty state (L86-137): searching shows "No customers found" and "Try adjusting your search terms."; otherwise "No Customers Yet" and an "Add Your First Customer" button, which appears only without a search (L115).
- Rows: name link to `/customers/:id/` with "Customer ID: #id" (L164-173); phone or "No phone number" (L177-197); View link; Edit (`onEdit`); Delete (`onDelete`), disabled with a spinner while `deletingId` matches (L199-251).

#### CustomerActions: `customers/components/CustomerActions.tsx:32`
- Props: `customerId: number`, `initialActions: CustomerAction[]` (both required). No callback props.
- State:
  - `actions`, seeded once from `initialActions` (L37).
  - Quick-add: `title`, `dueDate`, `adding`, `addFieldErrors` (L40-45).
  - Inline edit: `editId`, `editTitle`, `editNote`, `editDueDate`, `editDone`, `editSaving`, `editFieldErrors` (L48-56).
  - Delete: `pendingDelete`, `deletingId` (L59-60).
- Effects: none.
- API calls: see section 1.4. The add call sends a trimmed title and `due_date` or `null` (L70-73). The new row is prepended (L74). The edit call replaces the row (L113-115). The checkbox call is optimistic and rolls back on failure (L127-147).
- Errors: `parseApiError` (L79, L119). Title field errors show inline (L183-187, L357-361). Other messages go to a toast (L81, L121, L145, L159).
- UI:
  - Header shows the open count (L340). Open items come first. Completed items sit in a `<details>` element labelled "Completed (N)" (L406-418).
  - Overdue: a due date earlier than local midnight, on an item not done, shows a red "Overdue · date" pill (L25-30, L238, L263-273). Otherwise the pill reads "Due date".
  - Inline edit form: title (required), note, due date, "Completed" checkbox, Cancel and Save (L166-236).
  - Delete is confirmed through `ConfirmDialog` (L423-433).

#### CustomerDocuments: `customers/components/CustomerDocuments.tsx:76`
- Props: `documents: CustomerProfile['documents']` (required). Arrays: `quotes`, `sales_orders`, `delivery_notes`, `invoices`.
- State: `filter: 'all' | DocKind` (L81). Effects and API: none.
- Logic: merges the four arrays, tags each row with its `kind`, and sorts newest first by `date`. A missing date sorts as 0 (L83-95).
- Filter chips: All, Quotes, Sales Orders, Delivery Notes, Invoices (L68-74, L106-121).
- Routes (`KIND_META`, L15-29): `/quotes/:id/`, `/sales-orders/:id/`, `/delivery-notes/:id/`, `/invoices/:id/`.
- Columns: Type; Reference (`doc.number`, or `#id` when absent, L61-64); Date (`formatDate(date, 'short')`, L161); Status (L31-59); Total (L164-167); "View →" link (L170-175).
- Events: none, only navigation links.

#### CustomerFormDialog: `customers/components/CustomerFormDialog.tsx:19`

| Prop | Type | Required |
|---|---|---|
| `open` | `boolean` | yes |
| `onClose` | `() => void` | yes |
| `name` | `string` | yes |
| `phone` | `string` | yes |
| `onNameChange` | `(value: string) => void` | yes |
| `onPhoneChange` | `(value: string) => void` | yes |
| `formError` | `string` or `null` | yes |
| `saving` | `boolean` | yes |
| `onSubmit` | `(e: FormEvent) => void` | yes |
| `mode` | `'create'` or `'edit'` (default `'create'`) | no |

- State: none (controlled). Effects: `formError` shown as `toast.error(formError, { dedupe: false })` (L34-37); `showModal`/`close` sync (L39-47).
- Events: `onSubmit` on form submit (L96); `onClose` on the dialog close event while `open` (L61-63); `onNameChange` and `onPhoneChange` on input (L128, L138).
- UI: Heading "Add New Customer" or "Edit Customer", and button "Save Customer" or "Save Changes", by `mode` (L68-75, L173). Name is HTML-required (L122-132). Phone is optional, `type="tel"` (L133-142). Close and Cancel are disabled while saving, and Escape is blocked (L49-51, L58-60).

#### CustomerFilterPicker: `customers/components/CustomerFilterPicker.tsx:17` (default export)

| Prop | Type | Required |
|---|---|---|
| `value` | `string` (empty string means all customers) | yes |
| `onChange` | `(customerName: string) => void` | yes |
| `disabled` | `boolean` | no |

- State: `open` (L19). The modal body mounts only while open (L92-101), so its search state resets each time.
- Body state: `search`, `debounced`, `fetched` (L121-127).
- Effects: open sync (L21-29); toast on error (L135-137); debounce (L139-142); focus (L144-147); fetch `searchQuoteCustomers(debounced)` (L149-163).
- API: `searchQuoteCustomers` (L151).
- Events: `onChange(customer.name)` on select (L97, L220); `onChange('')` on "All customers" (L198) and on the inline clear control (L55-65).
- UI: The trigger shows the value or "All Customers", plus a clear "×" when a value is set (L37-84). The current value is highlighted in the list (L222).
- The value is the customer **name**, not an id (L220). Two customers with the same name cannot be told apart.

### Hooks
None in `customers/`.

### Business logic (client side)
- Overdue test against local midnight (`CustomerActions.tsx:25-30`).
- Optimistic completion with rollback (`CustomerActions.tsx:127-147`).
- Related-document merge, newest-first sort, and `#id` fallback for document numbers (`CustomerDocuments.tsx:61-64, 83-95`).
- Status labels: quote `accepted` versus Active; sales order `fulfilled` versus Confirmed; delivery note `delivered` versus Pending; invoice `paid` versus Unpaid (`CustomerDocuments.tsx:31-59`).
- Not implemented here: sort toggling (page), customer create and update requests (through the page's `onSubmit`), customer deletion.

---

## 5. Companies (`companies/`)

### Purpose and workflow
A company is the issuer's profile: the "From" block on documents and the letterhead, logo, tax code, and commercial registration. `CompaniesPage` shows cards with search and an active filter. `QuoteFormPage` also uses `CompanyFormDialog` inline. Printed documents read company data through `useCompany` (section 11).

### Components

#### CompanyCard: `companies/components/CompanyCard.tsx:14`
- Props: `company: Company`, `onEdit(company)`, `onDelete(company)`, `onView(company)` (all required).
- State, effects, API: none.
- The whole card body is clickable and keyboard-activatable (Enter or Space) and calls `onView` (L17-28).
- Avatar: logo image, or the first letter of the name (L31-41). Active or Inactive badge (L46-56).
- Details: email (L62-79), phone (L80-97), "city, country" (L98-123), website (protocol stripped in the label; opens in a new tab with `rel="noreferrer"`; L124-148), tax code (L149-167).
- Footer buttons (each stops propagation): "Stats" calls `onView` (L170-194); "Edit" calls `onEdit` (L195-217); "Delete" calls `onDelete` (L218-240).

#### CompanyFilters: `companies/components/CompanyFilters.tsx:11`
- Props: `q: string`, `statusFilter: string`, `count: number`, `onQChange(value)`, `onStatusFilterChange(value)` (all required). No state.
- Status options: "All Companies" (empty value), `active`, `inactive` (L55-57). Count chip `N Companies` (L62).

#### CompanyGrid: `companies/components/CompanyGrid.tsx:11`
- Props: `companies: Company[]`, `onEdit`, `onDelete`, `onView` (all required). Responsive grid (L13). No empty state in this file.

#### CompanyFormDialog: `companies/components/CompanyFormDialog.tsx:28`
- Props: `open: boolean`, `editing: Company | null`, `form: CompanyFormState`, `formError: string | null`, `saving: boolean`, `onClose()`, `onSubmit(e: FormEvent)`, `onFieldChange<K>(key, value)` (all required).
- State: none (controlled by `form`). Effects: `formError` toast with `dedupe: false` (L41-44); `showModal`/`close` sync (L46-54). API: none.
- Fields:
  - Basic: Company Name (required, L101-109); Email, `type="email"` (L110-118); Phone (L119-126); Website, `type="url"` (L127-135).
  - Business: Tax Code (L144-151); Commercial Registration (L152-159).
  - Address: Street, Building, Area, City, Post Code, Country (`ADDRESS_FIELDS`, L19-26, rendered L168-177); Short Address (L178-189).
  - Settings: "Active Company" checkbox (L199-206); logo file input with `accept="image/*"` and a preview of the current logo when editing (L215-236). A change calls `onFieldChange('logo', file ?? null)` (L235).
- Submit label: "Save Company" or "Update Company" (L251-259). Close is blocked while saving (L56-58, L65-67, L81, L247).
- **There is no input for `terms` or `add_no`** (section 14).

#### companyForm.ts (helper, not a component)
- `CompanyFormState` (L3-21): all editable fields including `terms`, `add_no`, `is_active`, and `logo: File | null`.
- `emptyCompanyForm()` (L23-41): `is_active: true`, every string `''` (including `terms` and `add_no`), `logo: null`.
- `companyFormFromCompany(c)` (L43-63): copies every field from the record. `logo` is reset to `null`.
- `companyFormToPayload(form)` (L65-85): maps to `CompanyWritePayload`, including `terms`, `add_no` and `logo`.
- Used by `pages/CompaniesPage.tsx` and `pages/QuoteFormPage.tsx`.

### Hooks
None in `companies/`.

### Business logic (client side)
- New companies default to active (`companyForm.ts:39`).
- The form copy says "Enable this company for quotes and transactions" (`CompanyFormDialog.tsx:210`). Nothing in `features/` filters by `is_active`. The active flag affects only the card badge (`CompanyCard.tsx:46`).
- No other computation.

---

## 6. Dashboard (`dashboard/`)

### Purpose and workflow
Presentation components for the home page: KPI cards, quick-action links and two Plotly charts (revenue over time, sales split). Used by `pages/DashboardPage.tsx` (imports at L6-9; hook call at L76). Data comes from the page (`DashboardData` from `api/dashboard`).

### Components

#### ChartPanel: `dashboard/components/ChartPanel.tsx:13`
- Props: `title: string` (required); `description?: string`; `titleClassName?: string` (default `text-lg font-semibold text-quotex-text`); `headerRight?: ReactNode`; `children: ReactNode` (required); `className?: string` (default `''`); `bodyClassName?: string` (default `p-3`).
- Gradient header with title, optional description and optional right-aligned slot. Body wraps `children`. No state or effects.

#### MetricCard: `dashboard/components/MetricCard.tsx:43`
- Props: `label: string`, `value: ReactNode`, `hint: ReactNode`, `icon: ReactNode`, `tone: 'primary' | 'success' | 'secondary' | 'accent'` (all required).
- `TONE` map (L5-33) sets gradient and icon colours. Hover lift (L47). Value is 2xl bold (L58). No state.

#### QuickActionCard: `dashboard/components/QuickActionCard.tsx:37`
- Props: `to: string`, `title: string`, `subtitle: string`, `icon: ReactNode`, `tone` (same union as MetricCard) (all required).
- Renders a react-router `Link` (L40-51). No state.

### Hooks

#### usePlotlyCharts: `dashboard/components/usePlotlyCharts.ts:51`
- Signature: `usePlotlyCharts(revenueEl: RefObject<HTMLDivElement | null>, salesEl: RefObject<HTMLDivElement | null>, data: DashboardData | null): void`.
- Returns nothing.
- Behaviour:
  - Returns early when `data` is null (L57).
  - Calls `loadPlotly()` (L32-49). It resolves an existing `window.Plotly`, or injects a script tag for `https://cdn.plot.ly/plotly-2.35.2.min.js` once and caches the promise in `plotlyLoading` (L30, L35-48).
  - Draws the revenue chart (L65-104) from `data.revenue_chart.labels` and `values`: spline line with `tozeroy` fill, hover text "Revenue: $…", y-axis format `$,.0f`.
  - Draws the sales chart (L106-139) from `data.sales_chart.labels` and `values`: pie with a 45% hole, percent labels, colours in order primary, success, accent, secondary (L115), horizontal legend below.
  - Cleanup sets `cancelled` and purges both charts (L142-149). Dependencies: `[data, revenueEl, salesEl]` (L150).
- Failure modes are in section 14.

### Business logic (client side)
None. The hook formats and draws only. Colours are fixed constants (L4-12).

---

## 7. Taxes (`taxes/`)

### Purpose and workflow
Maintains tax profiles: name, decimal rate, description and active flag. Profiles feed the tax select in `QuoteFormMeta`. Used by `pages/TaxesPage.tsx` (TaxTable, TaxFormDialog) and `pages/QuoteFormPage.tsx` (TaxFormDialog inline).

### Components

#### TaxTable: `taxes/components/TaxTable.tsx:19`
- Props: `taxes: Tax[]`, `loading: boolean`, `error: string | null`, `q: string`, `busyId: number | null`, `onRetry()`, `onAdd()`, `onEdit(tax)`, `onToggle(tax)`, `onDelete(tax)` (all required).
- `AsyncState` wraps the table (L33-194). It shows loading, an error with retry (`onRetry`), and the empty content when `!loading && !error && taxes.length === 0` (L36).
- Empty copy (L56-69): "No profiles match your search." when `q` is set. Otherwise the "Add Your First Tax Profile" button appears.
- Columns: Status pill Active or Inactive (L91-103); Tax Name (L104-122); Rate `Number(rate).toFixed(3)` (L126); Percentage `Number(percentage).toFixed(2)%` (L131); Description or "No description" (L134-142); Created `formatDate(created_at)` (L145).
- Actions (L149-188):
  - Edit calls `onEdit` (L150-158).
  - The toggle calls `onToggle`. Its label is "Pause" when active, "Activate" when inactive (L173-177). Its title is "Deactivate Tax" or "Activate Tax" (L169).
  - Delete calls `onDelete` (L179-187). This component adds no confirmation step.
  - Row buttons are disabled when `busyId` matches the row. The toggle shows a spinner while busy (L171-172).

#### TaxFormDialog: `taxes/components/TaxFormDialog.tsx:17`
- Props: `open: boolean`, `mode: 'add' | 'edit'`, `form: TaxPayload`, `setForm(form: TaxPayload)`, `formErrors: TaxFieldErrors`, `submitting: boolean`, `onSubmit(e: FormEvent)`, `onClose()` (all required).
- State: none. Effects: `showModal`/`close` sync (L29-37). Closing is blocked while `submitting` (L39-41, L51-53).
- Heading and copy by `mode` (L61-68). The title id is `tax-form-title-${mode}` (L44).
- Add mode shows only the submit button (L95-109), so there is no Cancel button, only the ✕. Edit mode shows Cancel and "Update Tax Profile" (L111-133).
- Renders `TaxFormFields` with `idPrefix={mode}` (L89-94).

#### TaxFormFields: `taxes/components/TaxFormFields.tsx:12`
- Props: `form: TaxPayload`, `setForm(form: TaxPayload)`, `formErrors: TaxFieldErrors`, `idPrefix: string` (all required).
- Tax Name, required, placeholder "e.g., VAT, Sales Tax, GST" (L16-31).
- Tax Rate, required, `type="number"`, `step="0.0001"`, `min="0"`, `max="1"`, hint "Example: 0.15 = 15%" (L32-51).
- Description, optional textarea (L53-67).
- "Active Tax Profile" checkbox (L68-78).
- Inline errors are shown only for `name`, `rate` and `description` (L20, L36, L56).

### Hooks
None.

### Business logic (client side)
- The only client rule is the browser range check on rate, `0` to `1` (`TaxFormFields.tsx:41-45`). The rate is a fraction, not a percentage.
- The percentage shown in `TaxTable` is read from the API. This folder computes nothing.

---

## 8. Products (`products/`)

### Purpose and workflow
Product catalogue. `pages/ProductsPage.tsx` uses `ProductTable` (search, multi-select, delete). `pages/ProductFormPage.tsx` uses `ProductFormFields` (create and edit with live profit). `pages/ProductDetailPage.tsx` uses `ProductDetailView` (read-only, with profit analysis).

### Components

#### ProductTable: `products/components/ProductTable.tsx:17`

| Prop | Type | Required |
|---|---|---|
| `products` | `Product[]` | yes |
| `selected` | `Set<number>` | yes |
| `loading` | `boolean` | yes |
| `hasLoaded` | `boolean` | yes |
| `search` | `string` | yes |
| `busy` | `boolean` (default `false`) | no |
| `onToggleAll` | `(checked: boolean) => void` | yes |
| `onToggleOne` | `(id: number, checked: boolean) => void` | yes |
| `onDelete` | `(product: Product) => void` | yes |

- State, effects, API: none. Selection is owned by the parent.
- Select-all: checked when every visible product is selected. Indeterminate, set through a ref callback, when some are (L28-29, L40-42). Disabled when there are no products (L44). It acts only on the visible `products` prop.
- Header: "N Products" (L50) and a search chip (L51-55).
- Loading: spinner while `loading && !hasLoaded` (L73-78). Empty copy changes with `search` (L83-88). "Add Your First Product" link appears only without a search (L89-96).
- Row checkbox with `aria-label="Select <name>"` (L103-111). Columns: name, description, manufacturer (`manfacturer`), model (L112-129). Actions: View, Edit, Delete (disabled while `busy`) (L130-152).

#### ProductDetailView: `products/components/ProductDetailView.tsx:14`
- Props: `product: Product` (required). No state, effects or API.
- Read-only fields with `-` fallbacks (L22, L25, L28, L40).
- Cost and selling price through `formatMoney` (L31, L34).
- "Profit Analysis" uses the API fields `profit_margin` and `profit_amount` (L49, L53). It does not recompute them.
- Links: "Back to Products" to `/products/` and "Edit Product" to `/products/:id/edit/` (L65-75).

#### ProductFormFields: `products/components/ProductFormFields.tsx:11`
- Props: `form: ProductPayload`, `isEdit: boolean`, `onChange<K>(key, value)` (all required). No state, effects or API.
- Derived profit (L12-16):
  - `cost` and `sell` are `parseFloat(String(x)) || 0`.
  - `profitAmount = sell - cost`.
  - `profitMargin = cost > 0 ? (profitAmount / cost) * 100 : 0`.
  - Green when `profitAmount >= 0`, red otherwise.
- Fields: Product Name (required, L21-31); Product Type (L33-42); Manufacturer (id `manfacturer`, L44-53); Model Number (L55-64); Cost Price (required, `min="0.01"`, hint "Base price without profit", L66-78); Selling Price (required, `min="0.01"`, hint "Final selling price", L80-92); Description (L95-104).
- Profit box heading: "Current Profit Information" when `isEdit`, otherwise "Profit Analysis" (L106-120). Values use `toFixed(2)` (L113, L116).

### Hooks
None.

### Business logic (client side)
- Profit amount and margin in `ProductFormFields.tsx:12-16`. The margin base is cost. The backend uses the same base (`backend/models.py:121-125`), so the form and the detail page agree.

---

## 9. Delivery notes (`delivery-notes/`)

### Purpose and workflow
This folder contains only the print mapper and the status badge. The list and detail pages are `pages/DeliveryNotesPage.tsx` and `pages/DeliveryNoteDetailPage.tsx`. Deliver, undeliver and revert are page actions (`pages/DeliveryNoteDetailPage.tsx:79, 95, 110`).

### Components

#### DeliveryNotePrintDocument: `delivery-notes/components/DeliveryNotePrintDocument.tsx:12`
- Props: `note: DeliveryNoteDetail`, `company: Company | null`, `config: PrintPresetConfig` (required).
- Items carry name, description and quantity only (L27-32). No prices.
- `totals: null` (L33) and `terms: []` (L34). Company terms are not printed.
- Reference: `sales_order.order_number`, otherwise `Quote #<quote.id>` (L16). Section 11.4 has the full mapping.

#### DeliveryNoteStatusBadge: `delivery-notes/components/DeliveryNoteStatusBadge.tsx:3`
- Props: `status: string` (required). `delivered` shows "Delivered" (success). Any other value shows "Pending" (info) (L4-9).

### Hooks
None.

### Business logic (client side)
Display mapping only (`DeliveryNoteStatusBadge.tsx:4`; `DeliveryNotePrintDocument.tsx:16`).

---

## 10. Invoices (`invoices/`)

### Purpose and workflow
This folder contains only the print mapper and the status badge. Pages: `pages/InvoicesPage.tsx` and `pages/InvoiceDetailPage.tsx`. Mark paid and mark unpaid are page actions (`pages/InvoiceDetailPage.tsx:99, 117`).

### Components

#### InvoicePrintDocument: `invoices/components/InvoicePrintDocument.tsx:13`
- Props: `invoice: InvoiceDetail`, `company: Company | null`, `config: PrintPresetConfig` (required).
- Reference (L18-29): `sales_order.order_number`, otherwise `Quote #<quote.id>` when the invoice has a quote (quote is not shown when a sales order exists). A delivery note number follows on a new line when present.
- Tax label (L50-52): `Tax {tax_display_name} ({effective rate, 2 decimals}%)`.
- Terms (L56): company terms, then the literal "Payment due within 30 days".
- Payment status (L57): `paid` gives PAID, anything else UNPAID.

#### InvoiceStatusBadge: `invoices/components/InvoiceStatusBadge.tsx:3`
- Props: `status: string` (required). `paid` shows "Paid" (success). Any other value shows "Unpaid" (info) (L4-5).

### Hooks
None.

### Business logic (client side)
Display mapping and the payment-status string for print (`InvoicePrintDocument.tsx:57`). Mark paid and unpaid happen in pages.

---

## 11. Print (`print/`)

### 11.1 Components and hooks

#### PrintDocument: `print/components/PrintDocument.tsx:144`
- Props: `config: PrintPresetConfig` and `model: PrintViewModel` (both required).
- Pure renderer. Returns one `div.qp-page` per page. Logic in section 11.5.
- Exported types: `PrintDocumentItem`, `PrintDocumentCompany`, `PrintDocumentCustomer`, `PrintDocumentTotals`, `PrintViewModel`, `PrintDocumentProps` (L13-60).

#### PrintButton: `print/components/PrintButton.tsx:9`
- Props: `disabled?: boolean` (default `false`), `loading?: boolean` (default `false`), `onClick(): void` (required).
- Disabled while `disabled || loading`. Shows a spinner while loading (L20). Label "Print" (L21).
- Does not call `window.print()` itself. Pages pass `onClick={() => window.print()}` (for example `pages/QuoteDetailPage.tsx:202`).

#### PrintPortal: `print/components/PrintPortal.tsx:9`
- Props: `children: ReactNode` and `ready: boolean` (both required).
- When `ready`, creates `<div class="print-portal">`, appends it to `document.body`, and styles it `position: fixed; left: -99999px; width: 210mm` (L24-30). Renders `children` into it with `createPortal` (L45).
- Removes the element on unmount or when `ready` becomes false (L36-42).

#### useCompany: `print/hooks/useCompany.ts:10`
- Signature: `useCompany(companyId: number | null | undefined): { company: Company | null; loading: boolean; error: string | null }` (result type L4-8).
- Behaviour:
  - A null id returns `{ company: null, loading: false, error: null }` (L63).
  - Otherwise calls `getCompany(id)` (L39) in a microtask. On success sets `company`. On failure sets `company` to null and `error` to "Failed to load company." (L43-49).
  - `finally` records the settled id (L50-54). `loading` is `loading || settledId !== requestedId` (L67), so a result for an earlier id is never reported as current.
  - A `cancelled` flag drops stale responses.

#### usePrintConfig: `print/hooks/usePrintConfig.ts:13`
- Signature: `usePrintConfig(documentType: DocumentType | null): { config: PrintPresetConfig | null; loading: boolean }` (result type L8-11).
- Behaviour:
  - Calls `fetchPrintTemplate(documentType)` (L38). Stores `response.data.config` (L43).
  - The comment at L41-42 says the backend resolves the saved customization or the factory default.
  - On failure `config` becomes null and `loading` becomes false (L45-47). There is no error value.
  - Returns `config: null` until the fetched type matches the requested type (L63-65), so a stale template is never shown.

#### samples.ts (sample data)
- `sampleQuote`, `sampleSalesOrder`, `sampleDeliveryNote`, `sampleInvoice`, `SAMPLE_MODELS` and `sampleModelFor(documentType)` (`samples.ts:58-116`).
- Used by `pages/PrintTemplatesPage.tsx` to render the template editor preview (`PrintTemplatesPage.tsx:593`).

### 11.2 Render pipeline
1. The detail page loads the document and calls `usePrintConfig(type)` and `useCompany(companyId)` (for example `pages/QuoteDetailPage.tsx:54-55`).
2. A `*PrintDocument` mapper turns the document into a `PrintViewModel`: company fallback chain, items, totals, terms, and optional payment status (section 11.4).
3. `PrintDocument` splits items into pages of 9, drops hidden sections, columns and fields, orders them by their config arrays, and renders each page.
4. The page renders `PrintPortal` only when `config` exists (`pages/QuoteDetailPage.tsx:317-321`). `ready` is `quote !== null && !companyLoading`.
5. `PrintButton` is disabled until the document, config and company are ready (`pages/QuoteDetailPage.tsx:199-203`). Clicking it calls `window.print()`.
6. `print/print.css` is imported by the five detail and editor pages (not by feature code). Its `@media print` rule hides `body > *` except `.print-portal` (`print.css:347-356`), so only the portal is printed.

```mermaid
flowchart TD
  PAGE["Detail page in pages/, e.g. QuoteDetailPage"] --> CFG["usePrintConfig(documentType)<br/>fetchPrintTemplate"]
  PAGE --> CO["useCompany(company id)<br/>getCompany"]
  PAGE --> MAP["*PrintDocument mapper<br/>builds PrintViewModel"]
  CFG --> PD["PrintDocument<br/>paginate, filter, order, render sections"]
  CO --> MAP
  MAP --> PD
  PD --> PP["PrintPortal<br/>offscreen .print-portal div under body"]
  PB["PrintButton onClick"] --> WP["window.print()"]
  CSS["print.css @media print<br/>hides body children except .print-portal"] -.-> WP
```

### 11.3 Templates and presets
- There is one effective template per document type (quote, sales order, delivery note, invoice). The backend returns either the user's saved customization or the factory default. `usePrintConfig` returns it unchanged (`usePrintConfig.ts:41-43`).
- The renderer understands these ids:
  - **Sections** (switch at `PrintDocument.tsx:454-475`): `header`, `customer`, `items`, `totals`, `payment_status`, `terms`, `signature`, `footer`. Unknown ids render nothing.
  - **Fields** (checked with `fieldVisible`): `doc.title`, `doc.number`, `doc.date`, `doc.reference`, `company.name`, `company.email`, `company.phone`, `company.website`, `company.logo`, `company.tax_code`, `company.commercial_registration`, `customer.name`, `customer.phone`, `totals.subtotal`, `totals.tax`, `totals.total`.
  - **Item columns** (`PrintDocument.tsx:102-118`): `index`, `name`, `description`, `quantity`, `unit_price`, `total_price`. Unknown ids render blank cells (L139-140).
  - **Custom block placements** (`PrintDocument.tsx:162-175, 477-512`): `header_after`, `customer_after`, `items_after`, `totals_after`, `terms_before`, `terms_after`.
- Config objects carry `title`, `number_label`, `sections[]` (with `visible` and optional `label`), `fields` (a map of `{ visible, label }`), `item_columns[]` (with `visible` and `label`), and `custom_blocks[]` (with `id`, `placement`, `title`, `content`, `order`).
- Field and section labels fall back to built-in defaults in code (for example "Release date:", "Customer:", "Subtotal:").
- "Presets" as separate named variants do not exist in the frontend. The test suite asserts the editor has no "Add preset" control (`print/PrintLayer.test.tsx:300`).
- Template editing, saving and reset live in `pages/PrintTemplatesPage.tsx` and are outside this folder.

### 11.4 Per-document mapping (the four `*PrintDocument` components)

| Mapper | Number | Date | Reference | Items | Totals | Terms | Payment status |
|---|---|---|---|---|---|---|---|
| `QuotePrintDocument.tsx` | `quote.id` (L16) | `created_at`, else `quote_date` (L17) | none | name, model or `-`, quantity, unit and total price (L28-35) | subtotal; tax label `Tax N%` where N is `Math.round(tax_profile.percentage)` (L14, L36-41) | company terms, then the literal "This quote is valid for 14 days after release date" (L42-44) | none |
| `SalesOrderPrintDocument.tsx` | `order_number` (L16) | `created_at` (L17) | `Quote #<quote.id>` (L18) | same as quote (L29-36) | subtotal; `Tax N%` as for quote (L14, L37-42) | company terms only (L43) | none |
| `InvoicePrintDocument.tsx` | `invoice_number` (L16) | `created_at` (L17) | sales order number, else `Quote #<id>`, plus delivery note number (L18-29) | same as quote (L40-47) | subtotal; `Tax {tax_display_name} ({rate}%)` (L48-55) | company terms, then "Payment due within 30 days" (L56) | `paid` gives PAID, else UNPAID (L57) |
| `DeliveryNotePrintDocument.tsx` | `delivery_number` (L14) | `created_at` (L15) | sales order number, else `Quote #<id>` (L16) | name, description, quantity only (L27-32) | `null` (L33) | `[]` (L34) | none |

Company block, shared by all four (`QuotePrintDocument.tsx:19-27` and equivalents):
- Name: company, then embedded company, then "Company Name".
- Email and phone: company, then embedded company, then empty.
- Tax code: company, then embedded company.
- Website, logo and commercial registration: company only.
- Items: `description = model_number || '-'`.

### 11.5 Layout rules (`PrintDocument.tsx`)
- **Pagination**: fixed 9 items per page (L11, L74-92). Pages are cut by item count, not by measured height. A page with no items still renders, with "No items in this <title>" (L304-309). The index column continues across pages (L85).
- **Repeated on every page**: the header (L177-236), the customer section (L238-272), the footer with "Page X of Y" (L433-452), and custom blocks placed `header_after` and `customer_after` (L500-501).
- **Last page only**:
  - Totals, either in the items table footer (L277-349) or as a standalone table when there is no items section (L354-397).
  - Payment status (L399-406).
  - Terms and Conditions (L408-420).
  - Signature block with fixed labels "Received by", "Signature", "Date" (L422-431).
  - Custom blocks `items_after` and `totals_after` (L502-503), and `terms_before` and `terms_after` (L479-485).
- **Totals rows** need both the section and the field to be visible. The tax row also needs a non-null `taxLabel` (L283, L362).
- **Header**: logo (`company.logo`), company name as `h1`, email, phone, website. On the right: `config.title` as `h2`, a number line (`number_label` plus number), the reference, and a date line (L177-236).
- **Customer section**: heading defaults to "Customer:" (L257). Two rows, name and phone, with labels from config (L240-253).
- **Footer**: tax registration and commercial registration text when visible and present (L436-445).
- **Field visibility** uses strict `=== true` (L95-96). Section and column visibility use a truthy filter (L145-146).
- **Custom block content** is rendered as escaped text with `white-space: pre-wrap` (`print.css:321-324`). The test at `print/PrintLayer.test.tsx:255-271` checks that HTML is escaped.
- **Column widths** are fixed per id: index 5%, name 20%, description 35%, quantity 10%, unit price 15%, total price 15%, unknown 15% (L102-112). They are not normalized.
- **Money**: `formatMoney` gives two decimals with no currency symbol and no thousands separator (`shared/format.ts:2-5`).
- **Dates**: `formatDate(model.date, 'long')` (L193). A null date shows an em dash (`shared/format.ts:17`).

### 11.6 Stylesheet (`print/print.css`)
- `@page { size: A4; margin: 20mm }` (L3-6).
- `.print-portal` is positioned off-screen (L8-13).
- `.qp-page` is a white card, `min-height: 100vh`, `max-width: 210mm` (L71-82). Editor preview overrides set 210 by 297 mm (L90-94).
- Section styles for header, item tables, totals, terms, footer, payment status and the signature grid (L108-345).
- `@media print` (L347-396): hides body children except the portal; makes the portal static; hides `.no-print` and `.qp-controls`; removes page padding and shadows; forces a page break after each `.qp-page`; keeps tables and rows from breaking across pages (L381-395).
- The file header (L1) says it mirrors `templates/pdfTemplates/templateQuote.html`. No such file exists in the repository (section 14).

### 11.7 Tests
`print/PrintLayer.test.tsx` covers:
- Resolution of factory and saved templates through `usePrintConfig` (L157-171).
- Factory layouts for quote, delivery note, invoice and sales order (L174-220).
- Visibility and label overrides (L222-233), section and column ordering (L235-253), and custom block escaping and placement (L255-271).
- The template editor flows in `pages/PrintTemplatesPage` (L274-431).
- `PrintButton` disabled state and `window.print` call (L434-451).
- `PrintPortal` placement under body, plus regex checks on `print.css` (L453-461).

---

## 12. Cross-feature document flow

### 12.1 Flow diagram

```mermaid
flowchart LR
  CUS["Customers<br/>CustomerTable, CustomerActions, CustomerDocuments"]
  PRD["Products<br/>ProductSelectModal, ProductFormFields"]
  CMP["Companies<br/>CompanyFormDialog, companyForm"]
  TAX["Taxes<br/>TaxFormDialog, TaxFormFields"]
  Q["Quote<br/>QuoteFormMeta, QuoteItemsEditor, QuoteTable"]
  SO["Sales order<br/>SalesOrderTable, SalesOrderDetailItems"]
  DN["Delivery note<br/>DeliveryNotePrintDocument, DeliveryNoteStatusBadge"]
  INV["Invoice<br/>InvoicePrintDocument, InvoiceStatusBadge"]
  PRN["Print layer<br/>PrintDocument, PrintPortal, usePrintConfig, useCompany"]

  CUS -->|"CustomerSelectModal in quote form"| Q
  PRD -->|"ProductSelectModal in quote form"| Q
  CMP -->|"company select in QuoteFormMeta"| Q
  TAX -->|"tax select in QuoteFormMeta"| Q
  Q -->|"convertQuoteToSalesOrder (pages)"| SO
  Q -->|"convertQuoteToDeliveryNote (pages)"| DN
  Q -->|"convertQuoteToInvoice (pages)"| INV
  SO -->|"createDeliveryNote(salesOrderId) (pages)"| DN
  SO -->|"createInvoiceFromSalesOrder (pages)"| INV
  DN -->|"createInvoiceFromDeliveryNote (pages)"| INV
  Q --> PRN
  SO --> PRN
  DN --> PRN
  INV --> PRN
  CMP -.->|"header, logo, tax code, terms"| PRN
```

### 12.2 Handoffs and what each feature shows

| From | To | Inside `features/` | Action wiring (outside `features/`) |
|---|---|---|---|
| Customers | Quote, sales order, invoice and delivery note lists | `CustomerFilterPicker` filters by name (`QuoteFilters.tsx:43`, `SalesOrderFilters.tsx:48`) | `pages/DeliveryNotesPage.tsx:11`, `pages/InvoicesPage.tsx:8` |
| Customers | All related documents | `CustomerDocuments` links to `/quotes/`, `/sales-orders/`, `/delivery-notes/`, `/invoices/` (`CustomerDocuments.tsx:15-29`) | `pages/CustomerDetailPage.tsx` |
| Customers | Quote form | `CustomerSelectModal` search; `CustomerFormDialog` for inline create | `pages/QuoteFormPage.tsx` |
| Products | Quote form | `ProductSelectModal` search returns `QuoteProduct` | `pages/QuoteFormPage.tsx:197` maps the chosen product into a line (`productId: product.id`) |
| Companies | Quote form | `QuoteFormMeta` company select; `CompanyFormDialog` inline create | `pages/QuoteFormPage.tsx` |
| Taxes | Quote form | `QuoteFormMeta` tax select; `TaxFormDialog` inline create | `pages/QuoteFormPage.tsx`, `pages/TaxesPage.tsx` |
| Quote detail | Sales order | `SalesOrderTable` links back to the source quote (`SalesOrderTable.tsx:74-79`); the empty state tells users to convert from a quote (L54) | `convertQuoteToSalesOrder` in `pages/QuoteDetailPage.tsx:118` |
| Quote detail | Delivery note or invoice | Print references show the quote id when no sales order exists (`DeliveryNotePrintDocument.tsx:16`, `InvoicePrintDocument.tsx:20-21`) | `convertQuoteToDeliveryNote` (L122), `convertQuoteToInvoice` (L126) in `pages/QuoteDetailPage.tsx` |
| Sales order | Delivery note | Delivery note print shows the order number (`DeliveryNotePrintDocument.tsx:16`) | `createDeliveryNote` in `pages/SalesOrderDetailPage.tsx:124` |
| Sales order | Invoice | Invoice print shows the order number (`InvoicePrintDocument.tsx:20`) | `createInvoiceFromSalesOrder` in `pages/SalesOrderDetailPage.tsx:137` |
| Delivery note | Invoice | Invoice print shows the delivery number (`InvoicePrintDocument.tsx:22-26`) | `createInvoiceFromDeliveryNote` (defined in `api/invoices.ts`), called from `pages/DeliveryNoteDetailPage.tsx:131` |
| Invoice | Payment | `InvoiceStatusBadge`; print payment status (`InvoicePrintDocument.tsx:57`) | `markInvoicePaid`, `markInvoiceUnpaid` in `pages/InvoiceDetailPage.tsx:99, 117` |
| Any document | Print | Each `*PrintDocument` mapper feeds `PrintDocument` | Detail pages wire `PrintButton` and `PrintPortal` |
| Companies | Print | `useCompany` overrides company fields on every printed document | Detail pages call `useCompany` |
| Print templates | Print | `usePrintConfig` returns the saved or factory template | `pages/PrintTemplatesPage.tsx` edits the template |
| Dashboard | Charts | `usePlotlyCharts`, `MetricCard`, `ChartPanel`, `QuickActionCard` | `pages/DashboardPage.tsx` |

Feature code does not implement conversions, status transitions, discounts or document numbering. Those belong to `api/` and `pages/`.

---

## 13. Tests

- `customers/components/CustomerFilterPicker.test.tsx` (3 tests): opens the modal and selects a customer by name; the inline clear control calls `onChange('')`; the "All customers" option calls `onChange('')`.
- `print/PrintLayer.test.tsx`: described in section 11.7. It also covers the editor page (`pages/PrintTemplatesPage`).
- No tests exist for quotes, sales orders, companies, products, taxes, `CustomerActions`, or the invoice and delivery-note mappers. The PrintLayer tests render delivery-note and invoice layouts through `PrintDocument` with hand-built configs, not through their mappers.

---

## 14. Notes and gotchas

Items are ordered roughly by impact. Line numbers point to the cited code.

### 14.1 Likely bugs and correctness risks

1. **Company `terms` and `add_no` cannot be edited.** `CompanyFormDialog` has no input for either field, and no page in `frontend/src` has one either (`pages/CompanyDetailPage.tsx:262-264` only displays them). `companyForm.ts:30, 38` sets empty defaults for new companies, and `companyFormFromCompany` copies existing values unchanged. Yet `terms` drives the terms block on quote, sales order and invoice prints (`QuotePrintDocument.tsx:13`, `SalesOrderPrintDocument.tsx:13`, `InvoicePrintDocument.tsx:14`), and `pages/CompanyDetailPage.tsx:262-264` displays both fields. As far as `features/` shows, a company's terms can only be set outside the UI.

2. **Date-only strings can display one day early.** `formatDate` passes its input to `new Date(iso)` (`shared/format.ts:18`). A date-only value such as `2026-01-05` parses as UTC midnight, so users west of UTC see the previous day. The API sends `due_date` as a `DateField` in `YYYY-MM-DD` form (`backend/models.py:256`, `backend/payloads/customers.py:14`), so `CustomerActions.tsx:272` can show it one day early. `isOverdue` appends `T00:00:00` to get local midnight (L29), so the overdue flag is right while the displayed date may not be. `quote_date` is a `DateTimeField` (`backend/models.py:141`), so the shift does not apply to the `formatDate` call in `QuoteTable.tsx:95`.

3. **Quote date differs between screen and print.** `QuoteTable` shows `quote_date` (L95). `QuotePrintDocument` prefers `created_at` (L17). If they differ, the screen and printout disagree.

4. **Tax label differs between screen and print.** Quote detail shows the effective rate with two decimals (`QuoteDetailItems.tsx:78-80`). The quote print uses `Math.round(tax_profile.percentage)` (`QuotePrintDocument.tsx:14, 38`), so 15.5% prints as "Tax 16%". The invoice print uses a third format: display name plus effective rate, two decimals (`InvoicePrintDocument.tsx:50-52`). Sales order print matches the quote print (`SalesOrderPrintDocument.tsx:14, 39`).

5. **Client-side legal text cannot be changed.** Quote print adds "This quote is valid for 14 days after release date" (`QuotePrintDocument.tsx:43-44`). Invoice print adds "Payment due within 30 days" (`InvoicePrintDocument.tsx:56`). These literals are not part of `PrintPresetConfig` and appear even when company terms are empty.

6. **Print pagination ignores height.** Each page holds 9 items (`PrintDocument.tsx:11`). Long descriptions in the 35%-wide column can push a page past A4 height, and nothing measures that.

7. **Hidden fields default to off.** `fieldVisible` requires `visible === true` (`PrintDocument.tsx:95-96`). A saved template that lacks a field id hides that field, even if the renderer supports it. Confirm the backend merges new defaults into saved templates.

8. **Currency formatting differs.** Printed amounts use `formatMoney`, with no symbol and no thousands separator (`PrintDocument.tsx:135-137, 329-345`). Screens prefix a literal `$` (for example `QuoteTable.tsx:100`, `QuoteItemsEditor.tsx:170`, `CustomerDocuments.tsx:166`). The currency is hard-coded in many places, so the UI cannot support other currencies. Confirm the printed format is intended.

9. **Delivery notes never show a total in customer documents.** The profile endpoint omits `total` for delivery notes (`backend/payloads/customers.py:56-59`), so the Total cell shows "—" (`CustomerDocuments.tsx:165-167`), while the other three kinds show amounts. A `null` total cannot come from this endpoint: the backend's `money` returns `"0.00"` for `None` (`backend/payloads/common.py:4-6`). Confirm the "—" is intended.

10. **Customer filter matches by name, as a substring.** `CustomerFilterPicker.tsx:220` passes `c.name`. The backend list endpoints filter with `customer_profile__name__icontains` (`backend/services/quotes.py:44`, and the same pattern in `sales_orders.py`, `invoices.py` and `delivery_notes.py` under `backend/services/`). A selected name therefore also matches any customer whose name contains it, for example "Acme" also matches "Acme Holdings". Two customers with the same name cannot be told apart, and the applied chip shows only the name (`QuoteFilters.tsx:97-100`).

11. **Dashboard charts depend on a runtime CDN load with no error handling.** Plotly is not in `package.json`. `usePlotlyCharts.ts:14` loads `https://cdn.plot.ly/plotly-2.35.2.min.js` at runtime. `loadPlotly().then(...)` has no `catch` (L62), so a failed load is an unhandled promise rejection. The rejected promise stays cached in `plotlyLoading` (L30, L35), so the load is never retried until the page reloads. Nothing shows the user an error.

12. **`usePrintConfig` has no error state.** On failure it returns `config: null` and `loading: false` (`usePrintConfig.ts:45-47`). Pages then keep the print button disabled (for example `pages/QuoteDetailPage.tsx:199-203`) and show no message.

13. **Company load errors are silently ignored.** `useCompany` returns an `error` string (`useCompany.ts:48`). All four detail pages destructure only `company` and `loading` (`pages/QuoteDetailPage.tsx:54`, `pages/SalesOrderDetailPage.tsx:46`, `pages/InvoiceDetailPage.tsx:47`, `pages/DeliveryNoteDetailPage.tsx:45`). Printing then falls back to the company data embedded in the document, with no notice.

14. **`CustomerActions` ignores prop changes after mount.** `initialActions` only seeds state (`CustomerActions.tsx:37`). `CustomerDetailPage` is safe today: it shows a spinner instead of the profile while loading (`pages/CustomerDetailPage.tsx:171-173`), which unmounts the component, and it refetches only when `id` changes (L101). Any other parent that keeps `CustomerActions` mounted and passes new `initialActions` will show stale rows.

15. **Whitespace-only titles pass validation.** The title input is HTML-`required` (L180 and L355). The value is trimmed before sending (L71), so "   " passes the browser check and is sent as `""`. The backend rejects a blank title (`backend/forms/customer_forms.py:70-74`), and the 400 error appears inline (L80-81).

16. **Silent fallback in quote selects.** If `taxProfileId` or `companyId` matches neither the options nor the fallback, the native select displays its first option ("No Tax (0%)" or "Choose a company...") while the parent's state still holds the id (`QuoteFormMeta.tsx:94-105, 129-148`).

17. **Quantity is truncated for display.** `QuoteItemsEditor.tsx:64` uses `parseInt`, so fractional quantities are cut in the line total. The quantity input has no `step` attribute (L156-164). Confirm the API accepts fractional quantities.

18. **Logo `null` has unclear meaning on save.** `companyFormFromCompany` sets `logo: null` (`companyForm.ts:61`). The file input resets to `null` when no file is chosen (`CompanyFormDialog.tsx:235`). Whether `null` means "keep" or "remove" depends on `api/companies`, which is not checked here.

19. **Tax rate shows three decimals, but the model stores four.** `TaxFormFields.tsx:42` allows `step="0.0001"`, and the `Tax.rate` field is `decimal_places=4` (`backend/models.py:57`). `TaxTable.tsx:126` formats the rate with `toFixed(3)`, so a stored rate such as `0.0755` is displayed rounded and the user cannot see the stored value.

20. **Select-all covers visible rows only.** `ProductTable.tsx:28-29, 43` use the `products` prop, so "select all" selects only the rows on the current page. The `selected` set is owned by the parent. `pages/ProductsPage.tsx:63` clears it after every successful load, so selections do not carry over between searches or pages.

21. **Quote line `productId` is unused in this folder.** `newQuoteLine` sets it (`quoteLineItem.ts:15`), but no component in `features/` reads it.

### 14.2 Accessibility and interaction

22. **Interactive content nested inside a button.** The `CustomerFilterPicker` trigger is a `<button>` that contains a `<span role="button">` clear control (`CustomerFilterPicker.tsx:37-70`).
23. **Nested buttons inside a link role, and Enter opens the wrong target.** `CompanyCard` makes the whole card a `role="link"` element (L17-28) that contains action buttons (L170-241). The card's `onKeyDown` (L22-27) also receives keydown from the nested buttons, because keydown bubbles. It calls `preventDefault()` and `onView`, so Enter or Space on a focused Edit or Delete button opens the company's view instead. Keyboard users cannot activate Edit or Delete.
24. **Drag-and-drop line reorder is mouse-only.** `QuoteItemsEditor` uses HTML5 drag events on a handle (L85-97). There is no keyboard reorder, and HTML5 drag events generally do not fire on touch devices. There is also no `onDragLeave` (L68-81), so the dashed target highlight stays on the last row hovered until the drag ends.
25. **Inconsistent wording on the tax toggle.** The button reads "Pause" (`TaxTable.tsx:174`) while its title reads "Deactivate Tax" (L169).
26. **Tax delete confirmation lives in the page, not the component.** `TaxTable.tsx:179-187` calls `onDelete` directly. `pages/TaxesPage.tsx:245-254` wraps the delete in `ConfirmDialog`, so any other consumer of `TaxTable` must add its own confirmation. Customer follow-up deletes also use `ConfirmDialog` (`CustomerActions.tsx:423-433`).
27. **Tax add dialog has no Cancel button.** Add mode shows only a submit button and the ✕ (`TaxFormDialog.tsx:95-109`).
28. **Tax errors for other fields are not shown.** Only `name`, `rate` and `description` errors display inline (`TaxFormFields.tsx:20, 36, 56`).
29. **Count labels do not pluralise.** `QuoteTable.tsx:31`, `SalesOrderTable.tsx:21`, `CompanyFilters.tsx:62` and `ProductTable.tsx:50` show "1 Quotes", "1 Sales Orders", "1 Companies" and "1 Products".

### 14.3 Inconsistencies between features

30. **Status badge colours disagree.** An unpaid invoice is `info` in `InvoiceStatusBadge.tsx:5` but `error` in `CustomerDocuments.tsx:57`. A pending delivery note is `info` in `DeliveryNoteStatusBadge.tsx:8` but `neutral` in `CustomerDocuments.tsx:50`.
31. **Unknown statuses are shown as open.** Any non-`accepted` quote shows "Active" (`QuoteTable.tsx:105-106`). Any non-`fulfilled` order shows "Confirmed" (`SalesOrderStatusBadge.tsx:4-9`). Any non-`delivered` note shows "Pending", and any non-`paid` invoice shows "Unpaid". If the backend adds statuses such as cancelled or expired, they will display as open. The backend enumeration is not checked here.
32. **Cost and profit visibility differs.** Quote detail shows cost and profit (`QuoteDetailItems.tsx:40-51`). The sales order detail hides both (`SalesOrderDetailItems.tsx:34-37`). Confirm this is intended.
33. **Missing-company copy differs.** "No Company Selected" in `QuoteParties.tsx:22` versus "No Company Recorded" in `SalesOrderParties.tsx:22`.

### 14.4 Duplicated logic

34. **Four print mappers repeat the company fallback and item mapping.** See `QuotePrintDocument.tsx:19-35`, `SalesOrderPrintDocument.tsx:20-36`, `InvoicePrintDocument.tsx:31-47` and `DeliveryNotePrintDocument.tsx:18-32`. A shared helper would prevent drift.
35. **Three picker modals repeat the same shell.** Each has a `<dialog>`, a session remount, a 300 ms debounce, a stale-response guard and a toast on error: `CustomerSelectModal.tsx:62-186`, `ProductSelectModal.tsx:67-210` and `CustomerFilterPicker.tsx:112-236`. The two customer pickers are nearly identical. They differ in the "All customers" option, the "+ New Customer" button (`CustomerSelectModal` only), selecting a name versus an object, and whether the parent or the component owns the open state.
36. **The dialog open and close effect appears six times.** `CustomerFormDialog.tsx:39-47`, `CompanyFormDialog.tsx:46-54`, `TaxFormDialog.tsx:29-37`, `CustomerSelectModal.tsx:22-30`, `ProductSelectModal.tsx:27-35` and `CustomerFilterPicker.tsx:21-29`.
37. **Status badges are implemented in five places.** `QuoteTable` inline (L103-107), `SalesOrderStatusBadge`, `DeliveryNoteStatusBadge`, `InvoiceStatusBadge`, and `CustomerDocuments.statusBadge` (L31-59). The last one has different tones (item 30).
38. **Quote and sales order detail components are near-duplicates.** `QuoteParties` and `SalesOrderParties`; `QuoteDetailItems` and `SalesOrderDetailItems`.
39. **Money formatting bypasses the shared helper.** `ProductSelectModal.tsx:200` and `ProductFormFields.tsx:113, 116` call `toFixed(2)` directly. The output matches `formatMoney` for finite numbers.
40. **Profit is computed in one place and shown from the API in another.** `ProductFormFields.tsx:12-16` computes it. `ProductDetailView.tsx:49-53` displays the API values.
41. **Filter bars duplicate markup.** `QuoteFilters.tsx` and `SalesOrderFilters.tsx` repeat the date inputs and the applied-filter chips.

### 14.5 Stale comments, dead code and external references

42. **Stale comment.** `print/hooks/useCompany.ts:45-46` mentions "the document converters". No converter module exists in `frontend/src`, and that is the only occurrence of "converter" there.
43. **Missing template referenced.** `print/print.css:1` says the stylesheet mirrors `templates/pdfTemplates/templateQuote.html`. No such file exists in the repository.
44. **Unused selectors.** `.qp-controls`, `.qp-print-btn`, `.qp-back-btn` and `.qp-status` in `print.css` are not referenced by any `.ts` or `.tsx` file.
45. **Possible blank pages in print.** `.qp-page` uses `min-height: 100vh` in print too (`print.css:75, 370`). This may create extra blank pages depending on the viewport. Not verified; check in print preview.
46. **Stylesheet is global.** `print.css` classes such as `.qp-page` and `.qp-items-table` are global, not scoped. They are imported by five pages (`pages/QuoteDetailPage.tsx:20`, `pages/SalesOrderDetailPage.tsx:20`, `pages/InvoiceDetailPage.tsx:20`, `pages/DeliveryNoteDetailPage.tsx:17`, `pages/PrintTemplatesPage.tsx:15`).

### 14.6 Missing guards and tests

47. **No test coverage for most modules.** See section 13.

### 14.7 Found in the 2026-11-10 review

48. **Conversion copy disagrees with the page and the backend.** The sales-order empty state says "Convert an accepted quote from its detail page" (`SalesOrderTable.tsx:54`). The quote detail page offers sales-order conversion for any quote without a sales order (`pages/QuoteDetailPage.tsx:231`). The backend converts any quote that has no sales order yet; `create_sales_order_from_quote` (`backend/services/sales_orders.py:81`) does not check the quote's status. (The old view comment saying conversion "no longer requires the quote to be accepted" was removed with the service layer.) Confirm whether the copy or the gate is the intended behaviour.

---

## 15. TODOs

A search of `frontend/src` for `TODO`, `FIXME`, `HACK` and `XXX` found no markers. The features folder has no TODO comments.
