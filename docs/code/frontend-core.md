# Frontend core (QuoteX React SPA)

Snapshot date: 2026-11-10. Source: working tree on branch `main`, including uncommitted edits to `frontend/src/pages/LoginPage.tsx`.

Scope: `frontend/` config files, `src/main.tsx`, `src/App.tsx`, routing, `src/api/`, `src/auth/`, `src/shared/`, `src/components/ui/`, `src/components/layout/`, `src/pages/`, `src/test/`. `src/features/` is documented elsewhere and is referenced here only where pages use it. Unless noted, file paths are relative to `frontend/src/`. Config files are written with their `frontend/` path (for example `vite.config.ts`, `package.json`). Paths starting with `main/` or `backend/` are repo-root paths.

Checks run for this document:
- `npx tsc -p tsconfig.app.json --noEmit`: passes.
- `npx eslint .`: 106 files, 0 errors, 0 warnings.
- `npx vitest run`: 2 files, 18 tests, all passing.
- `npm run build` was not run, so `frontend/dist` was not regenerated.

Route entries: 24 path routes (plus two pathless layout routes). Route page components: 22. API modules: 12, plus the `client.ts` instance.

---

## 1. Tech stack and versions

Installed versions were read from `frontend/node_modules`. Declared ranges come from `frontend/package.json`.

| Area | Package | Installed | Declared | Notes |
|---|---|---|---|---|
| UI | react, react-dom | 19.2.7 | ^19.2.7 | `createRoot`; `use()` for context reads |
| Routing | react-router-dom | 7.18.1 | ^7.18.1 | `BrowserRouter`, `Routes`, `NavLink`, `Navigate`, `useSearchParams` |
| HTTP | axios | 1.18.1 | ^1.18.1 | one shared instance (section 6) |
| PDF | pdfjs-dist | 6.1.200 | ^6.1.200 | PDF to JPEG for product import; dynamically imported |
| Build | vite | 8.1.4 | ^8.1.1 | no custom `build` options |
| Build | @vitejs/plugin-react | 6.0.3 | ^6.0.3 | |
| Build | @rolldown/plugin-babel, babel-plugin-react-compiler | 0.2.3, 1.0.0 | ^0.2.3, ^1.0.0 | React Compiler preset added to the babel plugin (`vite.config.ts:11`) |
| Styling | tailwindcss, @tailwindcss/vite | 4.3.2 | ^4.3.2 | Tailwind v4, CSS-first config in `src/index.css`; no `tailwind.config.*` or `postcss.config.*` |
| Styling | daisyui | 5.6.16 | ^5.6.16 | enabled with `@plugin "daisyui"` (`src/index.css:2`) |
| Language | typescript | 6.0.3 | ~6.0.2 | `strict` is not set; TypeScript 6.0 defaults it to true (section 12, item 43) |
| Lint | eslint | 10.7.0 | ^10.6.0 | flat config `eslint.config.js` |
| Lint | typescript-eslint | 8.63.0 | ^8.62.0 | `recommended` (not type-aware) |
| Lint | eslint-plugin-react-hooks | 7.1.1 | ^7.1.1 | `flat.recommended` |
| Lint | eslint-plugin-react-refresh | 0.5.3 | ^0.5.3 | `configs.vite` |
| Test | vitest | 4.1.10 | ^4.1.10 | jsdom environment |
| Test | jsdom | 29.1.1 | ^29.1.1 | |
| Test | @testing-library/react, jest-dom, user-event | 16.3.2, 7.0.0, 14.6.3 | ^16.3.2, ^7.0.0, ^14.6.3 | |

Runtime used for the checks above: Node v24.19.0, npm 11.17.0.

---

## 2. npm scripts (`package.json:6-13`)

| Script | Command | Purpose |
|---|---|---|
| `dev` | `vite` | dev server with HMR; proxies API paths to Django (section 3) |
| `build` | `tsc -b && vite build` | type-checks both tsconfig projects, then writes `dist/` |
| `lint` | `eslint .` | lint all `.ts`/`.tsx` (`dist` ignored) |
| `test` | `vitest run` | one-shot test run |
| `test:watch` | `vitest` | watch mode |
| `preview` | `vite preview` | serves the built `dist/` locally |

---

## 3. Build output and how Django serves it

### 3.1 Build output
- `vite.config.ts` sets no `build` options, so Vite defaults apply. Output goes to `frontend/dist/`, which is git-ignored (`frontend/.gitignore`).
- Current contents:
  - `index.html`
  - `assets/index-<hash>.js` (app bundle)
  - `assets/index-<hash>.css`
  - `assets/pdf-<hash>.js` (lazy pdfjs chunk)
  - `assets/pdf.worker.min-<hash>.mjs` (pdf.js worker)
  - `logo/QuoteX.svg`, `logo/QuoteXLogowithouttext.svg` (copied from `public/logo/`)
- `index.html` references `/assets/...` as absolute paths, so the app must be served from the origin root.

### 3.2 Django side
- `main/settings.py:200-205`: `FRONTEND_DIST_DIR = BASE_DIR / 'frontend' / 'dist'` in development; `RUNTIME_DIR / 'frontend_dist'` in the frozen (PyInstaller) build.
- `main/urls.py:39-44`: the catch-all `serve_frontend` routes come last, after `admin/`, `backend.urls` (the `/api/...` routes), `media/`, and `static/`.
- `main/frontend_views.py:34-65` (`serve_frontend`):
  - Resolves the requested path under the dist directory and returns 404 if it escapes (traversal guard).
  - Existing file: returned with a MIME type guessed from the extension. Every file except `index.html` gets `Cache-Control: public, max-age=31536000, immutable`.
  - Anything else: `index.html` as `text/html` (SPA fallback, so deep links survive refresh). `index.html` gets no Cache-Control header.
  - Dist directory missing: 404 with a message to run `npm run build`.
- Because the catch-all matches every path, unknown `/api/...` URLs also return `index.html` with status 200 (section 12, item 5).

### 3.3 Development
- `vite.config.ts:13-20` proxies `/api`, `/admin`, `/static`, `/media` to `http://127.0.0.1:8000`. Django must be running there.
- The Vite port is not pinned, so Vite's default applies.

---

## 4. App bootstrap, providers, state

### 4.1 Mount order (`src/main.tsx:9-19`)
```
<StrictMode>
  <BrowserRouter>
    <ToastProvider>
      <SessionProvider>
        <App />          // Routes (App.tsx)
```
`src/index.css` is the first local import in `main.tsx` (line 4), so it loads before `App` and the providers.

### 4.2 State and data fetching
- No global store and no query library (no Redux, React Query, or SWR).
- Shared state is limited to three contexts:
  - `SessionContext` (`src/auth/session.ts:13`)
  - `ToastContext` (`src/components/ui/ToastProvider.tsx:46`)
  - `PageHeaderTargetContext` (`src/components/ui/PageHeader.tsx:5`)
- Each page owns its data in `useState`. Requests start from `useEffect`. The usual shape is a request started inside `queueMicrotask`, guarded by a `cancelled` flag (for example `pages/DashboardPage.tsx:66-74` and `pages/ProductDetailPage.tsx:25-50`).
- Paginated list pages keep a `loadSeq` ref and drop responses whose sequence number is no longer current (for example `pages/ProductsPage.tsx:53-71` and `pages/QuotesPage.tsx:31-50`).
- Search debounce:
  - ProductsPage: 500 ms (`:42-51`)
  - CustomersPage: 350 ms (`:82-92`)
  - CompaniesPage: 300 ms (`:92-98`)
  - Quotes, Sales Orders, Delivery Notes, Invoices, Taxes: filters apply on an explicit Apply, Filter, or Search action.
- Mutations call the API, show a toast, then either refetch the list or replace local state with the response body (for example `pages/QuoteDetailPage.tsx:84-96`).
- No client cache: every mount or filter change refetches.
- Session bootstrap runs once on mount (section 7).
- Theme: `index.html:2` hard-codes `data-theme="light"`. Nothing in `src/` switches themes.

---

## 5. Route table

Source: `src/App.tsx:27-60`. Every route except `/login` sits under `RequireAuth` (`App.tsx:31`) and then `AppLayout` (`App.tsx:32`). The only auth check is "signed in"; there are no role checks, so any signed-in user can reach every page.

| Path | Page component (`file:line`) | Auth |
|---|---|---|
| `/login` | LoginPage (`App.tsx:30`) | Public |
| `/` | DashboardPage (`App.tsx:33`) | Required |
| `/products/` | ProductsPage (`App.tsx:34`) | Required |
| `/products/add/` | ProductFormPage (`App.tsx:35`) | Required |
| `/products/import/` | ProductImportPage (`App.tsx:36`) | Required |
| `/products/:id/` | ProductDetailPage (`App.tsx:37`) | Required |
| `/products/:id/edit/` | ProductFormPage (`App.tsx:38`) | Required |
| `/quotes/` | QuotesPage (`App.tsx:39`) | Required |
| `/quotes/add/` | QuoteFormPage (`App.tsx:40`) | Required |
| `/quotes/:id/` | QuoteDetailPage (`App.tsx:41`) | Required |
| `/quotes/:id/edit/` | QuoteFormPage (`App.tsx:42`) | Required |
| `/sales-orders/` | SalesOrdersPage (`App.tsx:43`) | Required |
| `/sales-orders/:id/` | SalesOrderDetailPage (`App.tsx:44`) | Required |
| `/delivery-notes/` | DeliveryNotesPage (`App.tsx:45`) | Required |
| `/delivery-notes/:id/` | DeliveryNoteDetailPage (`App.tsx:46`) | Required |
| `/invoices/` | InvoicesPage (`App.tsx:47`) | Required |
| `/invoices/:id/` | InvoiceDetailPage (`App.tsx:48`) | Required |
| `/customers/` | CustomersPage (`App.tsx:49`) | Required |
| `/customers/:id/` | CustomerDetailPage (`App.tsx:50`) | Required |
| `/companies/` | CompaniesPage (`App.tsx:51`) | Required |
| `/companies/:id/` | CompanyDetailPage (`App.tsx:52`) | Required |
| `/taxes/` | TaxesPage (`App.tsx:53`) | Required |
| `/settings/ai/` | AiSettingsPage (`App.tsx:54`) | Required |
| `/settings/print-templates/` | PrintTemplatesPage (`App.tsx:55`) | Required |

Other routing facts:
- There is no catch-all route. A path that matches no route makes `App` render `null`, so the whole page is blank: no sidebar and no shell. In development, React Router also logs a "No routes matched" warning. (Not checked in a browser.)
- Sidebar entries come from `NAV` (`src/components/layout/AppLayout.tsx:16-85`):
  - Dashboard, Products.
  - Sales (group): Quotes, Sales Orders, Delivery Notes, Invoices.
  - Customers, Companies.
  - Settings (group): Tax Profiles (`/taxes/`), AI Settings, Print Templates. Settings has no route of its own.
- Detail routes read `:id` with `useParams` and convert it with `Number(id)`. A non-numeric id is passed through as `NaN`.

---

## 6. API client layer

### 6.1 Base client (`src/api/client.ts:3-7`)

```ts
export const api = axios.create({
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})
```

- No `baseURL`. All calls are relative (`/api/...`), so they are same-origin in production and proxied in development.
- No request or response interceptors, no timeout, no retry. A 401 or 403 is just an error for the calling code.
- CSRF: axios copies the `csrftoken` cookie into an `X-CSRFToken` header for same-origin requests. Django sets that cookie through `MeView`, which is decorated with `ensure_csrf_cookie` (`backend/views/api_auth_views.py:55-56`). The app calls `GET /api/auth/me/` on every load before any POST, so the cookie is in place. The frontend never fetches a token explicitly.

### 6.2 Error handling (`src/shared/apiError.ts`)

- `parseApiError(err, fallback)` returns `{ message, fields, messages }`. Non-axios errors return the fallback with no fields.
- Response body is parsed in this order (`apiError.ts:36-56`):
  1. a string body is the message;
  2. a `detail` string is the message;
  3. an `error` string is the message;
  4. field dictionary: each key becomes `key: message`, except `__all__` and `non_field_errors`, which are unprefixed. The `detail` and `error` keys are skipped here. The messages are joined with spaces;
  5. otherwise the fallback.
- `apiErrorMessage(err, fallback)` returns just the string.
- Pages special-case some status codes:
  - 404 becomes "X not found" (`ProductDetailPage.tsx:13-16`, and the same pattern in the quote, sales order, delivery note, invoice, company, and customer detail pages).
  - 400 with an `errors` array drives per-row errors on import commit (`ProductImportPage.tsx:221-236`).
  - `code: 'restricted'` opens the force-delete flow (`CompaniesPage.tsx:183-188`).
- Field errors are flattened into one toast in some places (`ProductFormPage.tsx:95-106`, `QuoteFormPage.tsx:45-58`) and shown inline in others (`TaxesPage.tsx:119-120`).

### 6.3 API modules

Conventions:
- Pages pass `|| undefined` for empty filters so axios omits them from the query string.
- "Returns" is the axios generic type. `AxiosResponse<any>` means the call is untyped.
- All paths are relative to the origin.

#### `auth.ts`
Types:
- `User { id: number; username: string }`
- `LoginPayload { username: string; password: string; remember_me: boolean }`

| Function | Request | Returns |
|---|---|---|
| `fetchMe()` | GET `/api/auth/me/` | `AxiosResponse<User>` |
| `login(data: LoginPayload)` | POST `/api/auth/login/`, body = `LoginPayload` | `AxiosResponse<User>` |
| `logout()` | POST `/api/auth/logout/` | `AxiosResponse<any>` |

#### `aiSettings.ts`
Types:
- `AiSettings { base_url: string; model_id: string; has_api_key: boolean; api_key_hint: string }`
- `AiSettingsPayload { base_url: string; model_id: string; api_key?: string }`

| Function | Request | Returns |
|---|---|---|
| `fetchAiSettings()` | GET `/api/ai-settings/` | `AxiosResponse<AiSettings>` |
| `updateAiSettings(data: AiSettingsPayload)` | PUT `/api/ai-settings/`, body = payload | `AxiosResponse<AiSettings>` |

#### `dashboard.ts`
Types:
- `ChartData { labels: string[]; values: number[] }`
- `DashboardData { total_quotes; total_products; total_customers: number; total_revenue: number; revenue_chart: ChartData; sales_chart: ChartData; last_updated: string }`

| Function | Request | Returns |
|---|---|---|
| `fetchDashboard()` | GET `/api/dashboard/` | `AxiosResponse<DashboardData>` |

#### `products.ts`
Types:
- `Product { id; name; description; product_type; manfacturer; model_number; cost_price: string; selling_price: string; profit_margin: number; profit_amount: string }`
- `ProductPayload { name; description; product_type; manfacturer; model_number: string; cost_price: string | number; selling_price: string | number }`
- `ProductListResponse { results: Product[]; count; page; num_pages; page_size; has_next; has_previous; start_index; end_index; search }`
- `BulkDeleteResponse { deleted: number; blocked: number }`
- `ExtractedProduct { name; description; product_type; manfacturer; model_number; detected_price: string | null; source: string | null; duplicate: null | { id; name } }`
- `ExtractProductsResponse { products: ExtractedProduct[] }`
- `CommitImportResponse { created: number }`
- `CommitImportError { index: number; fields: Record<string, string[]> }`
- `CommitImportErrorResponse { errors: CommitImportError[] }`

| Function | Request | Returns |
|---|---|---|
| `fetchProducts(params?: { search?; page? })` | GET `/api/products/` | `ProductListResponse` |
| `fetchProduct(id)` | GET `/api/products/{id}/` | `Product` |
| `createProduct(data)` | POST `/api/products/` | `Product` |
| `updateProduct(id, data)` | PUT `/api/products/{id}/` | `Product` |
| `deleteProduct(id)` | DELETE `/api/products/{id}/` | `AxiosResponse<any>` |
| `bulkDeleteProducts(ids: number[])` | POST `/api/products/bulk-delete/`, body `{ ids }` | `BulkDeleteResponse` |
| `extractProducts(files: File[])` | POST `/api/products/import/extract/`, multipart, repeated field `files` | `ExtractProductsResponse` |
| `commitImportedProducts(products: ProductPayload[])` | POST `/api/products/import/commit/`, body `{ products }` | `CommitImportResponse` |

#### `customers.ts`
Types:
- `Customer { id: number; name: string; phone: string }`
- `CustomerListResponse` (pagination fields plus `results: Customer[]`)
- `CustomerCreatePayload { name: string; phone?: string }`
- `CustomerDoc { id; number: string | null; date: string | null; status: string; total?: string; paid_at?: string | null }`
- `CustomerAction { id; title; note; done: boolean; due_date: string | null; created_at: string | null; updated_at: string | null }`
- `CustomerActionWritePayload { title?; note?; due_date?: string | null; done? }`
- `CustomerProfile`:
  - `customer: Customer`
  - `stats`: `total_documents`; `quotes: { count; total }`; `sales_orders: { count; total }`; `delivery_notes: { count; delivered }`; `invoices: { count; total; paid; outstanding }`; `outstanding_balance`; `open_actions`; `first_activity`; `last_activity`
  - `documents`: `quotes`, `sales_orders`, `delivery_notes`, `invoices`, each `CustomerDoc[]`
  - `actions: CustomerAction[]`

| Function | Request | Returns |
|---|---|---|
| `fetchCustomers(params?: { page?; search?; ordering? })` | GET `/api/customers/` | `CustomerListResponse` |
| `createCustomer(data)` | POST `/api/customers/` | `Customer` |
| `updateCustomer(id, data)` | PUT `/api/customers/{id}/` | `Customer` |
| `deleteCustomer(id)` | DELETE `/api/customers/{id}/` | `AxiosResponse<any>` |
| `getCustomerProfile(id)` | GET `/api/customers/{id}/profile/` | `CustomerProfile` |
| `listCustomerActions(customerId)` | GET `/api/customers/{id}/actions/` | `{ results: CustomerAction[] }` (no callers, section 12) |
| `createCustomerAction(customerId, data)` | POST `/api/customers/{id}/actions/` | `CustomerAction` |
| `updateCustomerAction(customerId, actionId, data)` | PATCH `/api/customers/{id}/actions/{actionId}/` | `CustomerAction` |
| `deleteCustomerAction(customerId, actionId)` | DELETE `/api/customers/{id}/actions/{actionId}/` | `AxiosResponse<any>` |

#### `companies.ts`
Types:
- `Company { id; name; email; phone; tax_code; commercial_registration; terms; street; building; area; post_code; add_no; country; city; short_address; website: string; logo: string | null; is_active: boolean }`
- `CompanyListParams { q?; status_filter?; page? }`
- `CompanyListResponse` (pagination fields plus `results: Company[]`)
- `CompanyWritePayload`: `name` plus optional text fields (`email`, `phone`, `tax_code`, `commercial_registration`, `terms`, `street`, `building`, `area`, `post_code`, `add_no`, `country`, `city`, `short_address`, `website`), `is_active?: boolean`, `logo?: File | null`
- `CompanyStats { quotes: { count; total: number }; sales_orders: { count; total: number }; invoices: { count; total; paid }; created_at: string | null }`
- `CompanyDeleteRestriction { code: 'restricted'; detail: string; stats: { quotes; sales_orders; invoices } }`

Write helper `toFormData` (`companies.ts:80-89`): appends each of the 15 text fields when defined and not null, always appends `is_active` as `'true'` or `'false'`, and appends `logo` only when it is a `File`. Create and update therefore always send `multipart/form-data`.

| Function | Request | Returns |
|---|---|---|
| `listCompanies(params = {})` | GET `/api/companies/` with `q`, `status_filter`, `page` (empty values omitted) | `CompanyListResponse` |
| `getCompany(id)` | GET `/api/companies/{id}/` | `Company` |
| `createCompany(data)` | POST `/api/companies/`, multipart | `Company` |
| `updateCompany(id, data)` | PUT `/api/companies/{id}/`, multipart | `Company` |
| `getCompanyStats(id)` | GET `/api/companies/{id}/stats/` | `CompanyStats` |
| `deleteCompany(id, { force? })` | DELETE `/api/companies/{id}/`, adds `?force=1` when `force` is true | `AxiosResponse<any>` |

#### `taxes.ts`
Types:
- `Tax { id; name; rate: string; percentage: number; description; is_active: boolean; created_at: string }`
- `TaxPayload { name: string; rate: string | number; description?: string; is_active: boolean }`
- `TaxListParams { page?; q? }`
- `TaxListResponse` (pagination fields plus `results: Tax[]`)
- `TaxFieldErrors = Record<string, string[]>`

| Function | Request | Returns |
|---|---|---|
| `fetchTaxes(params = {})` | GET `/api/taxes/` with `page`, `q` | `TaxListResponse` |
| `createTax(data)` | POST `/api/taxes/` | `Tax` |
| `updateTax(id, data)` | PUT `/api/taxes/{id}/` | `Tax` |
| `deleteTax(id)` | DELETE `/api/taxes/{id}/` | `AxiosResponse<any>` |
| `toggleTaxActive(id)` | POST `/api/taxes/{id}/toggle/` | `Tax` |

#### `quotes.ts`
Types:
- `QuoteCustomer { id; name; phone }`
- `QuoteCompany { id; name; email; phone; tax_code; city; full_address }`
- `QuoteTaxProfile { id; name; rate: string; percentage: number; is_active?: boolean }`
- `QuoteProduct { id; name; model_number; manfacturer; cost_price: string | null; selling_price: string | null; price: string }`
- `QuoteItem { id; product: QuoteProduct; unit_price; cost_price; quantity: number; total_price; item_cost_total; item_profit; item_profit_margin: number }`
- `QuoteListItem { id; customer: QuoteCustomer; quote_date; created_at; total; status }`
- `QuoteDetail`:
  - `id`, `status`
  - `sales_order: { id; order_number } | null`
  - `delivery_notes: { id; delivery_number; status }[]`
  - `invoices: { id; invoice_number; status }[]`
  - `customer`, `company: QuoteCompany | null`, `tax_profile: QuoteTaxProfile | null`
  - `tax_rate`, `effective_tax_rate`, `effective_tax_rate_percentage: number`, `tax_display_name`
  - `quote_date`, `created_at`, `items: QuoteItem[]`
  - `subtotal`, `tax_amount`, `total`, `total_cost`, `total_profit`, `profit_margin_percentage: number`
- `QuoteItemPayload { product: number; unit_price: string | number; cost_price: string | number; quantity: number }`
- `QuoteWritePayload { customer: number; company_profile?: number | null; tax_profile?: number | null; items: QuoteItemPayload[] }`
- `QuoteListParams { page?; customer?; date_from?; date_to? }`
- `QuoteListResponse` (pagination fields plus `results: QuoteListItem[]` and echoed `customer`, `date_from`, `date_to`)
- `QuoteFormOptions { customers: QuoteCustomer[]; companies: { id; name; city }[]; tax_profiles: { id; name; rate; percentage }[]; manufacturers: string[] }`

| Function | Request | Returns |
|---|---|---|
| `fetchQuotes(params = {})` | GET `/api/quotes/` with `page`, `customer`, `date_from`, `date_to` | `QuoteListResponse` |
| `fetchQuote(id)` | GET `/api/quotes/{id}/` | `QuoteDetail` |
| `createQuote(data)` | POST `/api/quotes/` | `QuoteDetail` |
| `updateQuote(id, data)` | PUT `/api/quotes/{id}/` | `QuoteDetail` |
| `deleteQuote(id)` | DELETE `/api/quotes/{id}/` | `AxiosResponse<any>` |
| `fetchQuoteFormOptions()` | GET `/api/quotes/form-options/` | `QuoteFormOptions` |
| `searchQuoteCustomers(search?)` | GET `/api/quotes/selectors/customers/?search=` | `{ results: QuoteCustomer[] }` |
| `searchQuoteProducts(params = {})` | GET `/api/quotes/selectors/products/` with `search`, `manufacturer` | `{ results: QuoteProduct[] }` |

#### `salesOrders.ts`
This module also holds the quote-workflow calls (accept, unaccept, convert), which hit `/api/quotes/...`.

Types:
- `SalesOrderQuoteBrief { id: number; quote_date?: string | null }`
- `SalesOrderItem { id; product: { id; name; model_number; manfacturer }; unit_price; quantity; total_price }`
- `SalesOrderListItem { id; order_number; quote: SalesOrderQuoteBrief; customer: QuoteCustomer; status; created_at; total }`
- `SalesOrderDetail`:
  - `id`, `order_number`, `quote`, `customer`, `company: QuoteCompany | null`, `tax_profile: QuoteTaxProfile | null`
  - `tax_rate`, `effective_tax_rate`, `effective_tax_rate_percentage`, `tax_display_name`
  - `status`, `created_at`, `items: SalesOrderItem[]`
  - `delivery_notes: { id; delivery_number; status }[]`
  - `invoice: { id; invoice_number; status } | null`
  - `subtotal`, `tax_amount`, `total`
- `SalesOrderListParams { page?; customer?; status?; date_from?; date_to? }`
- `SalesOrderListResponse` (pagination fields plus `results: SalesOrderListItem[]` and echoed filters)

| Function | Request | Returns |
|---|---|---|
| `fetchSalesOrders(params = {})` | GET `/api/sales-orders/` | `SalesOrderListResponse` |
| `fetchSalesOrder(id)` | GET `/api/sales-orders/{id}/` | `SalesOrderDetail` |
| `acceptQuote(id)` | POST `/api/quotes/{id}/accept/` | `QuoteDetail` |
| `unacceptQuote(id)` | POST `/api/quotes/{id}/unaccept/` | `QuoteDetail` |
| `convertQuoteToSalesOrder(id)` | POST `/api/quotes/{id}/convert-to-sales-order/` | `SalesOrderDetail` |
| `convertQuoteToDeliveryNote(id)` | POST `/api/quotes/{id}/convert-to-delivery-note/` | `DeliveryNoteDetail` |
| `convertQuoteToInvoice(id)` | POST `/api/quotes/{id}/convert-to-invoice/` | `InvoiceDetail` |
| `fulfillSalesOrder(id)` | POST `/api/sales-orders/{id}/fulfill/` | `SalesOrderDetail` |
| `unfulfillSalesOrder(id)` | POST `/api/sales-orders/{id}/unfulfill/` | `SalesOrderDetail` |
| `revertSalesOrderToQuote(id)` | POST `/api/sales-orders/{id}/revert-to-quote/` | `QuoteDetail` |

#### `deliveryNotes.ts`
Types:
- `DeliveryNoteListItem { id; delivery_number; sales_order: { id; order_number; company? } | null; quote: { id } | null; customer: QuoteCustomer; status; delivery_date: string | null; created_at: string | null }`
- `DeliveryNoteDetail { id; delivery_number; sales_order; quote; customer; company: QuoteCompany | null; status; delivery_date; received_by: string; created_at; items: { id; product: { id; name; model_number; manfacturer }; quantity: number }[]; invoices: { id; invoice_number; status }[] }`
- `DeliveryNoteListParams { page?; customer?; status?; date_from?; date_to? }`
- `DeliveryNoteListResponse` (pagination fields plus `results: DeliveryNoteListItem[]`)

| Function | Request | Returns |
|---|---|---|
| `fetchDeliveryNotes(params = {})` | GET `/api/delivery-notes/` | `DeliveryNoteListResponse` |
| `fetchDeliveryNote(id)` | GET `/api/delivery-notes/{id}/` | `DeliveryNoteDetail` |
| `createDeliveryNote(salesOrderId)` | POST `/api/sales-orders/{id}/create-delivery-note/` | `DeliveryNoteDetail` |
| `deliverDeliveryNote(id, receivedBy?)` | POST `/api/delivery-notes/{id}/deliver/`, body `{ received_by: receivedBy or '' }` | `DeliveryNoteDetail` |
| `undeliverDeliveryNote(id)` | POST `/api/delivery-notes/{id}/undeliver/` | `DeliveryNoteDetail` |
| `revertDeliveryNote(id)` | POST `/api/delivery-notes/{id}/revert/` | `AxiosResponse<any>` (the UI labels this "Delete Delivery Note") |

#### `invoices.ts`
Types:
- `InvoiceStatus = 'unpaid' | 'paid'`
- `InvoiceListItem { id; invoice_number; sales_order: { id; order_number } | null; quote: { id } | null; customer: QuoteCustomer; status: InvoiceStatus; total: string; created_at: string | null }`
- `InvoiceDetail { id; invoice_number; sales_order; quote; delivery_note: { id; delivery_number } | null; customer; company: QuoteCompany | null; tax_profile: QuoteTaxProfile | null; tax_rate; effective_tax_rate; effective_tax_rate_percentage; tax_display_name; status: InvoiceStatus; paid_at: string | null; payment_method: string; payment_reference: string; created_at; items: { id; product: { id; name; model_number; manfacturer }; unit_price; quantity; total_price }[]; subtotal; tax_amount; total }`
- `InvoiceListParams { page?; customer?; status?; date_from?; date_to? }`
- `InvoiceListResponse` (pagination fields plus `results: InvoiceListItem[]`)
- `InvoicePaymentPayload { payment_method?: string; payment_reference?: string }`

| Function | Request | Returns |
|---|---|---|
| `fetchInvoices(params = {})` | GET `/api/invoices/` | `InvoiceListResponse` |
| `fetchInvoice(id)` | GET `/api/invoices/{id}/` | `InvoiceDetail` |
| `createInvoiceFromSalesOrder(salesOrderId, deliveryNoteId?)` | POST `/api/sales-orders/{id}/create-invoice/`; body `{ delivery_note }` only when `deliveryNoteId` is given | `InvoiceDetail` |
| `createInvoiceFromDeliveryNote(deliveryNoteId)` | POST `/api/delivery-notes/{id}/create-invoice/` | `InvoiceDetail` |
| `markInvoicePaid(id, data = {})` | POST `/api/invoices/{id}/mark-paid/`, body `InvoicePaymentPayload` | `InvoiceDetail` |
| `markInvoiceUnpaid(id)` | POST `/api/invoices/{id}/mark-unpaid/` | `InvoiceDetail` |
| `revertInvoice(id)` | POST `/api/invoices/{id}/revert/` | `AxiosResponse<any>` (the UI labels this "Delete Invoice") |

#### `printTemplates.ts`
Types:
- `DocumentType = 'quote' | 'sales_order' | 'delivery_note' | 'invoice'`
- `PrintPresetSectionId = 'header' | 'customer' | 'items' | 'totals' | 'payment_status' | 'terms' | 'signature' | 'footer'`
- `PrintPresetSection { id: PrintPresetSectionId; visible: boolean; label?: string | null }`
- `PrintPresetField { visible: boolean; label: string | null }`
- `PrintPresetItemColumn { id: string; visible: boolean; label: string }`. Built-in ids are `index`, `name`, `description`, `quantity`, `unit_price`, `total_price`. Any other non-empty string is a custom column with a header and blank cells (comment at `printTemplates.ts:35-37`).
- `PrintPresetCustomBlockPlacement = 'header_after' | 'customer_after' | 'items_after' | 'totals_after' | 'terms_before' | 'terms_after'`
- `PrintPresetCustomBlock { id: string; placement; title: string; content: string; order?: number }`
- `PrintPresetConfig { version: number; document_type: DocumentType; title: string; number_label: string; sections: PrintPresetSection[]; fields: Record<string, PrintPresetField>; item_columns: PrintPresetItemColumn[]; custom_blocks: PrintPresetCustomBlock[] }`
- `PrintTemplateResponse { document_type; config: PrintPresetConfig; is_factory: boolean; config_version: number; id: number | null; created_at: string | null; updated_at: string | null }`. When `is_factory` is true, the config is the built-in default and `id` and `updated_at` are null (comment at `printTemplates.ts:70-72`).

| Function | Request | Returns |
|---|---|---|
| `fetchPrintTemplate(documentType)` | GET `/api/print-presets/?document_type=` | `PrintTemplateResponse` |
| `savePrintTemplate(documentType, config)` | PUT `/api/print-presets/`, body `{ document_type, config }` | `PrintTemplateResponse` |
| `resetPrintTemplate(documentType)` | DELETE `/api/print-presets/?document_type=` | `AxiosResponse<any>` |
| `fetchFactoryDefault(documentType)` | GET `/api/print-presets/factory-default/?document_type=` | `PrintPresetConfig` (no callers, section 12) |

---

## 7. Auth flow

Files: `src/auth/session.ts`, `src/auth/SessionProvider.tsx`, `src/api/auth.ts`, `src/pages/LoginPage.tsx`, `src/components/layout/AppLayout.tsx`.

1. **Context shape** (`session.ts:4-19`):
   - `status: 'loading' | 'authenticated' | 'anonymous' | 'error'`
   - `user: User | null`
   - `login(data: LoginPayload): Promise<void>`
   - `logout(): Promise<void>`
   - `useSession()` throws if used outside `SessionProvider`.

2. **Bootstrap** (`SessionProvider.tsx:12-34`). On mount, `fetchMe()` runs once (`GET /api/auth/me/`):
   - 200: user is set, status becomes `authenticated`.
   - 403: status becomes `anonymous`. The backend answers 403 here because the endpoint requires authentication and the only authenticator (DRF `SessionAuthentication`) provides no `WWW-Authenticate` header.
   - Anything else, including no response at all: status becomes `error`.

3. **Guard** (`RequireAuth`, `SessionProvider.tsx:53-82`), wrapped around the shell by `App.tsx:31`:
   - `loading`: full-screen spinner (`role="status"`).
   - `error`: text "Unable to reach the server. Refresh and try again." No retry control.
   - Not authenticated: `<Navigate to="/login" replace state={{ from: location }} />`.
   - Authenticated: `<Outlet />`.

4. **Login** (`LoginPage.tsx`):
   - Fields: username, password, and a "Remember me" checkbox that defaults to checked (`:26`).
   - Submit calls `login({ username, password, remember_me })`, which posts to `/api/auth/login/`. On success the provider stores the user and sets status `authenticated`. LoginPage then renders `<Navigate to={from} replace />` (`:41-43`).
   - `from` is the pathname saved by the guard (`:22-23`), defaulting to `/`. Query string and hash are dropped.
   - Failure shows a toast from `loginErrorMessage` (`:9-16`). A server `detail` or field message wins. Otherwise a 400, 401, or 403 gives "Invalid username or password.", and anything else gives "Unable to sign in. Check your connection and try again."
   - LoginPage renders the form for `anonymous` and `error` statuses and a spinner only while `loading`.
   - Session length is decided by the backend (`backend/views/api_auth_views.py:41-45`): `remember_me` gives a 14-day session; otherwise the session lasts for the browser session. The frontend only sends cookies (`withCredentials: true`).

5. **Logout** (`AppLayout.tsx:193-200`, `SessionProvider.tsx:42-46`). The sidebar button calls `logout()`, which posts to `/api/auth/logout/`. On success the provider clears the user, sets `anonymous`, and the page navigates to `/login` with `replace`. On failure the provider state is not changed and the toast "Logout failed. Try again." is shown.

6. **Token storage**: none. `src/` does not use `localStorage` or `sessionStorage`. Authentication is the Django session cookie plus the `csrftoken` cookie.

7. **Not checked**: there is no axios 401/403 interceptor and no periodic re-check. An expired server session is noticed only on the next full page load, or as individual failed requests that show error toasts.

---

## 8. Shared utilities and types

- **`src/shared/apiError.ts`**: exports `FieldErrors`, `ParsedApiError`, `parseApiError(err, fallback)`, `apiErrorMessage(err, fallback)`. Parsing order is in section 6.2.

- **`src/shared/format.ts`**:
  - `formatMoney(value: string | number)`: `parseFloat`, then `toFixed(2)`. No thousands separators. A non-numeric string is returned unchanged.
  - `formatDate(iso, style = 'short' | 'long')`: `null` or `undefined` gives `—`; an invalid date returns the raw string; otherwise `toLocaleDateString(undefined, ...)`, so the browser locale decides the format. `short` gives "Jan 5, 2026"; `long` gives "January 5, 2026".

- **`src/shared/compressUpload.ts`**, used only by `ProductImportPage`:
  - `MAX_UPLOAD_BYTES` = 25 MiB. The comment says it must match the backend `MAX_TOTAL_BYTES`. The two values match today (`backend/views/api_product_import_views.py:14`), but nothing in the frontend or its tests enforces that.
  - `prepareImportFiles(files)`:
    - PDFs over 3 MiB (12% of the budget) are rasterised to JPEG pages with pdfjs. Each page is at most 1600 px on its longest side and is encoded at JPEG quality 0.55 to 0.92, aiming at a per-page target. Smaller PDFs pass through unchanged.
    - Images over 3 MiB are re-encoded as JPEG. Above 4 MiB they are also downscaled, to no less than 35% of their dimensions. The JPEG is kept only if it is smaller than the original.
    - Other files pass through unchanged.
  - `batchFilesByRatio(files)`: greedy batches, each capped at 80% of the budget (20 MiB) and at 10 files.
  - `qualityForSize(size, targetBytes)`: exported JPEG quality curve.
  - pdfjs is loaded with a dynamic import. Its worker URL is built with `new URL(..., import.meta.url)`, which makes Vite emit `pdf.worker.min-<hash>.mjs`.

- **`src/auth/session.ts`**: `Status`, `SessionValue`, `SessionContext`, `useSession`.

- **`src/components/ui/classes.ts`**: Tailwind class-string constants (section 9).

- **`src/components/ui/ToastProvider.tsx`**: exports the types `ToastType = 'success' | 'error' | 'info' | 'warning'` and `ToastOptions` (section 9).

- **`src/api/*.ts`**: request and response types (section 6.3).

- **Theme tokens** (`src/index.css:4-23`): `primary` (#852221), `primary-light`, `primary-soft`, `primary-dark`; `secondary` with `-light`, `-muted`, `-dark`; `quotex-bg`, `quotex-surface`, `quotex-border`, `quotex-text`, `quotex-text-muted`, `quotex-accent`, `quotex-success`, `quotex-error`. Each token generates `bg-*`, `text-*`, and `border-*` utilities. Custom keyframes and utility classes are at `index.css:25-94`: `animate-fade-in-up`, `animate-fade-out-down` (unused), `animate-toast-in`, `animate-toast-out`, and a rule that hides the submenu chevron in the collapsed sidebar.

- **`src/test/setup.ts`**: see section 10.

---

## 9. UI component library

Files: `src/components/ui/*` and `src/components/layout/AppLayout.tsx`. All UI components are named exports except `AppLayout`, which is the default export.

### AsyncState (`ui/AsyncState.tsx`)
- Props: `loading?: boolean`, `error?: string | null`, `empty?: boolean`, `children`, `loadingLabel = 'Loading…'`, `emptyContent?`, `onRetry?: () => void`, `className?`.
- Renders in this priority: loading, then error, then empty, then children.
  - Loading: spinner with `role="status"` and `aria-label`.
  - Error: only a "Retry" button, and only when `onRetry` is given. The error text is not rendered; it appears only as a toast. The toast fires once per distinct error string and fires again after the error clears (`lastError` ref).
  - Empty: `emptyContent`, or "Nothing here yet.".
- Used by: AiSettingsPage, CompaniesPage, CompanyDetailPage, CustomerDetailPage, DashboardPage, ProductDetailPage, ProductFormPage, and the feature component `taxes/components/TaxTable` (used by TaxesPage). Several pages use it only as a spinner (`<AsyncState loading>{null}</AsyncState>`).

### ConfirmDialog (`ui/ConfirmDialog.tsx`)
- Props: `open: boolean`, `title: string`, `children`, `confirmLabel = 'Delete'`, `cancelLabel = 'Cancel'`, `busy = false`, `error?: string | null`, `onConfirm`, `onCancel`.
- Built on a native `<dialog>`: `showModal()` when `open` becomes true, `close()` when it becomes false.
- Escape is blocked while `busy`. Escape or a backdrop click calls `onCancel` if the dialog is still `open`. The backdrop is a `<form method="dialog">` button labelled "close".
- It never closes itself on confirm. The parent sets `open` to false.
- `error` is shown as a toast only, with `dedupe: false` (`ConfirmDialog.tsx:31-34`). No inline text.
- While `busy`, the confirm button shows a spinner and both buttons are disabled.
- Used by 12 pages: CompaniesPage, CustomerDetailPage, CustomersPage, DeliveryNoteDetailPage, InvoiceDetailPage, PrintTemplatesPage, ProductsPage, QuoteDetailPage, QuoteFormPage, QuotesPage, SalesOrderDetailPage, TaxesPage. It is also used by the feature component `customers/components/CustomerActions`.

### FormField (`ui/FormField.tsx`)
- Props: `label: string`, `htmlFor?`, `required = false`, `error?: string`, `hint?: string`, `children`, `className?`.
- A label with a red asterisk when `required`. `hint` is shown only when there is no error. `error` renders as a `<p role="alert">`.
- Used by AiSettingsPage and ProductImportPage, plus five feature components.

### PageHeader (`ui/PageHeader.tsx`)
- Props: `title: string`, `description?: string`, `leading?: ReactNode`, `children?: ReactNode`.
- Gradient `<h1>`. If `PageHeaderTargetContext` supplies an element (AppLayout provides one in the top navbar), the header is portaled there. Otherwise it renders inline.
- `children` are the action buttons.
- Used by 21 pages.

### Pagination (`ui/Pagination.tsx`)
- Props: `page: number`, `numPages: number`, `hasPrevious: boolean`, `hasNext: boolean`, `onPageChange(page)`, `startIndex?`, `endIndex?`, `count?`, `hideWhenSingle = true`.
- When `startIndex`, `endIndex`, and `count` are all given, shows "Showing X to Y of Z results". Always shows "Page N of M".
- Previous and Next buttons, and up to five numbered buttons (current page plus or minus two).
- Renders nothing when `numPages <= 1` unless `hideWhenSingle` is false.
- Used by 8 pages.

### Panel (`ui/Panel.tsx`)
- Props: `children`, `header?`, `className?`, `bodyClassName?`, `padded = false`.
- Bordered card with an optional gradient header. `padded` adds `p-6` to the body.
- Used by 14 pages, plus four feature components (`CustomerActions`, `CustomerDocuments`, `QuoteTable`, `SalesOrderTable`).

### StatusBadge (`ui/StatusBadge.tsx`)
- Props: `label: string`, `tone?: 'neutral' | 'info' | 'success' | 'error'` (default `neutral`).
- Pill badge. Used directly by six pages (DeliveryNoteDetailPage, DeliveryNotesPage, InvoiceDetailPage, InvoicesPage, QuoteDetailPage, SalesOrderDetailPage) and by five feature components (CustomerDocuments, QuoteTable, DeliveryNoteStatusBadge, InvoiceStatusBadge, SalesOrderStatusBadge). SalesOrderTable gets its badge through SalesOrderStatusBadge.

### ToastProvider and useToast (`ui/ToastProvider.tsx`)
- `useToast()` returns `{ success, error, info, warning, dismiss(keyOrId) }`. It throws if called outside `ToastProvider`.
- Options (`ToastOptions`):
  - `duration?: number`: auto-dismiss override in ms.
  - `persistent?: boolean`: never auto-dismiss.
  - `dedupe?: boolean`: default `true`; skip if a toast with the same type and message is already showing.
  - `key?: string`: update the existing toast with this key instead of stacking.
  - `action?: { label; onClick }`: button inside the toast. Clicking it also dismisses the toast.
- Defaults: success 4000 ms, info 4500 ms, warning 6000 ms, error persistent.
- Rendering: fixed top-right stack, `z-[9999]`, portaled to `document.body`, `aria-live="polite"`. Error toasts have `role="alert"`. Exit animation takes 220 ms.
- Used by 21 pages.

### Class constants (`ui/classes.ts`)
- `inputClass`, `selectClass`, `textareaClass`: daisyUI bordered controls with quotex colours and a primary focus border.
- `btnPrimary`: filled primary button with shadow.
- `btnSecondary`: bordered button with quotex text.
- `btnDanger`: filled button in the error colour.
- ProductImportPage defines its own `input-sm` variants locally (`ProductImportPage.tsx:37-40`).

### AppLayout (`layout/AppLayout.tsx`, default export)
The authenticated shell. Renders:
- a daisyUI `drawer` with a top navbar (hamburger toggle, mobile logo, and the page-header portal target);
- `<main>` containing `<Outlet />`, wrapped in `PageHeaderTargetContext.Provider` (`:239`);
- a sidebar (`drawer-side`) with the logo, the `NAV` menu, and a Logout button at the bottom.

Behaviour:
- Desktop (`lg` and up): sidebar open by default. Its toggle collapses it to an icon-only rail, where labels are hidden and tooltips come from `data-tip`.
- Below 1024 px: the drawer closes after any navigation (`closeDrawerOnMobile`, `:187-191`).
- Sales and Settings are collapsible groups (`CollapsibleNavItem`, `:87-159`). Clicking a group in the collapsed rail expands the drawer first (`:108-115`). A group opens automatically when one of its children is the current route.
- Logout: see section 7.
- Exports `NAV` (`:16`). Only this file uses it.
- Local `Icon` helper (`:161-176`). Icons across the app are inline SVG paths; there is no icon library.

### Lint suppressions
`react-refresh/only-export-components` is disabled in three places: `AppLayout.tsx:15` (`NAV`), `PageHeader.tsx:4` (context), and `ToastProvider.tsx:237` (`useToast`).

---

## 10. Pages

Each entry gives the purpose, the data loaded, user actions, and feature components used. Feature components are from `src/features/`.

### LoginPage (`/login`, `pages/LoginPage.tsx`)
- Purpose: sign-in form with branding.
- Data: none beyond session status. Redirects when already authenticated.
- Actions: submit credentials (`POST /api/auth/login/`); toggle Remember me.
- Feature components: none.

### DashboardPage (`/`, `pages/DashboardPage.tsx`)
- Purpose: business overview.
- Data: `fetchDashboard()` once on mount (`GET /api/dashboard/`). Retry on error through AsyncState.
- Shows:
  - four metric cards: total quotes, total products, total customers, total revenue (formatted with `toLocaleString`, two decimals, with a hard-coded `$` prefix);
  - a "last updated" stamp (en-US, 24-hour time);
  - two charts drawn by `usePlotlyCharts` from the payload's chart data;
  - four quick-action links: `/quotes/add/`, `/products/`, `/customers/`, `/companies/`.
- Actions: navigation and retry.
- Feature components: `dashboard/components/ChartPanel`, `MetricCard`, `QuickActionCard`, `usePlotlyCharts` (loads Plotly from a CDN; section 12, item 13).

### ProductsPage (`/products/`, `pages/ProductsPage.tsx`)
- Purpose: product catalog.
- Data: `GET /api/products/` with `search` (debounced 500 ms) and `page`. Server-paginated.
- Actions:
  - search and clear;
  - row selection with select-all for the current page;
  - bulk delete (`POST /api/products/bulk-delete/`) behind a ConfirmDialog. The toast reports how many were deleted and how many were blocked;
  - single delete (`DELETE /api/products/{id}/`) behind a ConfirmDialog;
  - links to Import Products and Add Product.
  - After an import redirect, reads `location.state.imported`, shows a success toast, and clears that state from history.
- Feature components: `products/components/ProductTable`.

### ProductDetailPage (`/products/:id/`, `pages/ProductDetailPage.tsx`)
- Data: `GET /api/products/{id}/`. A 404 shows "Product not found.".
- Actions: link to edit.
- Feature components: `products/components/ProductDetailView`.

### ProductFormPage (`/products/add/` and `/products/:id/edit/`, `pages/ProductFormPage.tsx`)
- Purpose: create or edit a product.
- Data: edit mode loads the product first. Create mode starts with an empty form.
- Actions: submit. Create posts to `/api/products/`; edit puts to `/api/products/{id}/`. On success it navigates to `/products/`.
- Server validation errors are merged into one toast: "Please correct the errors below:" followed by one line per field.
- Feature components: `products/components/ProductFormFields`.

### ProductImportPage (`/products/import/`, `pages/ProductImportPage.tsx`)
- Purpose: AI-assisted product import from PDFs and images.
- Stage 1, upload:
  - file picker, `accept=".pdf,.png,.jpg,.jpeg,.webp"`, multiple files;
  - `prepareImportFiles` then `batchFilesByRatio` run in the browser;
  - every batch is sent to `POST /api/products/import/extract/` (multipart field `files`). All batches run in parallel with no concurrency cap;
  - each batch's products are appended as they arrive, and the stage switches to review once any product comes back;
  - progress is a persistent toast with key `import-progress`.
- Stage 2, review:
  - a table on desktop (`lg` and up), cards on mobile;
  - each row can be selected, edited, or removed;
  - duplicates are flagged and start unselected;
  - cost and selling prices start blank; detected price is display-only;
  - client validation (`validateRow`, `:60-79`): name required; cost and selling prices positive; selling price at least cost price;
  - "Import selected" posts `POST /api/products/import/commit/` with the selected rows. On success it navigates to `/products/` with `state.imported`. On a 400 with an `errors` array, the matching rows get inline messages (matched by index among selected rows).
- Settings-related failures show a "Configure AI settings" toast action linking to `/settings/ai/`. `looksLikeSettingsError` (`:81-84`) is a regex on the message text.
- Feature components: none. The page has its own markup.

### QuotesPage (`/quotes/`, `pages/QuotesPage.tsx`)
- Data: `GET /api/quotes/` with customer, date-from, date-to, and page. Filters apply on the Apply button.
- Actions: create (link to `/quotes/add/`), filter and clear, delete behind a ConfirmDialog (`DELETE /api/quotes/{id}/`).
- Feature components: `quotes/components/QuoteFilters`, `QuoteTable`.

### QuoteFormPage (`/quotes/add/` and `/quotes/:id/edit/`, `pages/QuoteFormPage.tsx`)
- Purpose: create or edit a quote with line items.
- Data:
  - `fetchQuoteFormOptions()` (customers, companies, tax profiles, manufacturers), then in edit mode `fetchQuote(id)`. The two calls run in sequence (`:107-166`).
  - Edit mode seeds the lines, company, and tax profile from the quote.
  - Fallback objects keep the current company and tax profile selected even when they are missing from the options list.
- Actions:
  - pick a customer from a modal, or create one inline (`POST /api/customers/`);
  - pick a company, or create one inline (`POST /api/companies/`);
  - pick a tax profile, or create one inline (`POST /api/taxes/`);
  - add, reorder, and remove line items. Removing asks for confirmation. Products are picked from a modal backed by `/api/quotes/selectors/products/`;
  - live totals preview, computed in the browser: subtotal is the sum of unit price times quantity, tax is subtotal times the tax rate. The server total replaces it after save;
  - submit: client checks for a customer, a company, and at least one complete line item. Create posts to `/api/quotes/` and navigates to the new quote's detail page. Edit puts to `/api/quotes/{id}/` and navigates to the list. These two paths differ (section 12, item 20).
- Feature components: `companies/components/CompanyFormDialog`, `companyForm` helpers; `customers/components/CustomerFormDialog`; `quotes/components/CustomerSelectModal`, `ProductSelectModal`, `QuoteFormMeta`, `QuoteItemsEditor`, `quoteLineItem`; `taxes/components/TaxFormDialog`.

### QuoteDetailPage (`/quotes/:id/`, `pages/QuoteDetailPage.tsx`)
- Data: `GET /api/quotes/{id}/`. Also `useCompany(quote.company.id)` and `usePrintConfig('quote')`.
- Shows:
  - status badge (Accepted or Active);
  - links to the sales order, delivery notes, and invoices made from this quote;
  - parties, items, profit summary;
  - a "Notes" box with fixed copy.
- Actions:
  - Print: `window.print()` through PrintButton. The print document is rendered in a portal (PrintPortal).
  - Mark as Accepted, or Mark as Active: posts to `accept` or `unaccept`.
  - Convert to Sales Order, Delivery Note, or Invoice. Each has a confirm dialog and navigates to the new document. The three buttons are hidden once a sales order exists.
  - Edit Quote: link, shown for every quote (section 12, item 6).
- Feature components: `quotes/components/QuoteDetailItems`, `QuoteParties`, `QuoteProfitSummary`, `QuotePrintDocument`; `print/components/PrintButton`, `PrintPortal`; `print/hooks/useCompany`, `usePrintConfig`; `print/print.css`.

### SalesOrdersPage (`/sales-orders/`, `pages/SalesOrdersPage.tsx`)
- Data: `GET /api/sales-orders/` with customer, status, date range, and page. Filters apply on an explicit button.
- Actions: filter and clear. No mutations.
- Feature components: `sales-orders/components/SalesOrderFilters`, `SalesOrderTable`.

### SalesOrderDetailPage (`/sales-orders/:id/`, `pages/SalesOrderDetailPage.tsx`)
- Data: `GET /api/sales-orders/{id}/`. Also the company and `usePrintConfig('sales_order')`.
- Shows: status badge, linked quote, parties, items, linked delivery notes (or an empty message), and either an invoice link or a Create Invoice button.
- Actions:
  - Mark as Fulfilled (when status is `confirmed`), otherwise Mark as Confirmed. Posts to `fulfill` or `unfulfill`.
  - Revert to Quote: confirm dialog, then `POST revert-to-quote`, then navigate to the quote.
  - Create Delivery Note: `POST /api/sales-orders/{id}/create-delivery-note/`, then navigate to it.
  - Create Invoice: `POST /api/sales-orders/{id}/create-invoice/`, then navigate to it.
  - Print.
- Feature components: `sales-orders/components/SalesOrderDetailItems`, `SalesOrderParties`, `SalesOrderPrintDocument`, `SalesOrderStatusBadge`; print hooks and print components.

### DeliveryNotesPage (`/delivery-notes/`, `pages/DeliveryNotesPage.tsx`)
- Data: `GET /api/delivery-notes/` with customer, status (`pending` or `delivered`), date range, and page. Filters apply on an explicit button.
- Actions: filter, clear, open detail. No mutations.
- The filter markup is written inline in the page. Feature components: `CustomerFilterPicker` (customer filter) and `DeliveryNoteStatusBadge` (table).
- Feature components: `customers/components/CustomerFilterPicker`, `delivery-notes/components/DeliveryNoteStatusBadge`.

### DeliveryNoteDetailPage (`/delivery-notes/:id/`, `pages/DeliveryNoteDetailPage.tsx`)
- Data: `GET /api/delivery-notes/{id}/`. Also the company and `usePrintConfig('delivery_note')`.
- Shows: status, linked sales order or quote, "From" company block, "Deliver To" customer, items table, and a "Delivered on … received by …" banner when delivered.
- Actions:
  - Mark as Delivered: a hand-written overlay, not ConfirmDialog. Has an optional "Received by" field (max 100 characters). Posts to `deliver`.
  - Mark as Pending: posts to `undeliver`.
  - Delete Delivery Note: confirm dialog, which warns that the attached invoice will also be deleted. Posts to `revert`, then navigates to the sales order, the quote, or the list.
  - Create Invoice: `POST /api/delivery-notes/{id}/create-invoice/`. When invoices already exist, shows links to them instead.
  - Print.
- Feature components: `delivery-notes/components/DeliveryNotePrintDocument`, `DeliveryNoteStatusBadge`; print hooks and print components.

### InvoicesPage (`/invoices/`, `pages/InvoicesPage.tsx`)
- Data: `GET /api/invoices/` with customer, status (`unpaid` or `paid`), date range, and page. Filters apply on an explicit button.
- Actions: filter, clear, open detail.
- Totals are shown with a hard-coded `$` prefix.
- Feature components: `customers/components/CustomerFilterPicker`, `invoices/components/InvoiceStatusBadge`.

### InvoiceDetailPage (`/invoices/:id/`, `pages/InvoiceDetailPage.tsx`)
- Data: `GET /api/invoices/{id}/`. Also the company and `usePrintConfig('invoice')`.
- Shows: status, linked sales order or quote, delivery note, From and Bill To blocks, items table, summary (subtotal, tax with display name and rate, total), and a payment status panel (paid at, method, reference).
- Actions:
  - Mark as Paid: confirm dialog with optional payment method (max 50 characters) and reference (max 100). Posts to `mark-paid`.
  - Mark as Unpaid: confirm dialog, then `POST mark-unpaid`.
  - Delete Invoice: confirm dialog, then `POST revert`, then navigate to the sales order, the quote, or the list.
  - Print.
- Feature components: `invoices/components/InvoicePrintDocument`, `InvoiceStatusBadge`; print hooks and print components.

### CustomersPage (`/customers/`, `pages/CustomersPage.tsx`)
- Data: `GET /api/customers/` with `page`, `search`, and `ordering` (`name`, `-name`, `phone`, `-phone`).
  - Search is debounced 350 ms and also submits on Enter or the Search button.
  - Sorting is passed to `CustomerTable` through `onSort`. Clicking the same column again flips the direction (`:126-133`).
- Actions: add, edit, and delete. Add and edit share one dialog (`CustomerFormDialog`, mode `create` or `edit`). Delete asks for confirmation.
- Note: the single `onCreate` handler handles both create and update.
- Feature components: `customers/components/CustomerFormDialog`, `CustomerTable`.

### CustomerDetailPage (`/customers/:id/`, `pages/CustomerDetailPage.tsx`)
- Data: one call, `getCustomerProfile(id)` (`GET /api/customers/{id}/profile/`), which returns the customer, stats, documents, and actions.
- Shows:
  - identity banner;
  - four stat cards: total documents, quoted value, invoiced value, outstanding balance (`$` prefix hard-coded);
  - contact information;
  - a document summary;
  - the related documents list;
  - the follow-up action list.
- Actions:
  - Edit contact: `PUT /api/customers/{id}/` via the shared dialog;
  - Delete: `DELETE`, then navigate to `/customers/`;
  - "+ New Quote": link to `/quotes/add/`. It does not pre-select this customer.
- Feature components: `customers/components/CustomerActions` (seeded with `initialActions`), `CustomerDocuments`, `CustomerFormDialog`.

### CompaniesPage (`/companies/`, `pages/CompaniesPage.tsx`)
- Data: `GET /api/companies/` with `q` (debounced 300 ms), `status_filter`, and `page`.
- Shows: grid of company cards, count badge, filters.
- Actions:
  - Add and edit through `CompanyFormDialog`, which posts multipart data with an optional logo file.
  - Delete: plain confirmation, then `DELETE`. If the server replies with `code: 'restricted'`, a second dialog lists the linked quotes, sales orders, and invoices, and offers "Delete Completely". That sends `?force=1`.
  - Deep links: `?edit=<id>` and `?delete=<id>` fetch that company and open the matching dialog. The parameters are cleared afterwards. CompanyDetailPage uses these links.
- Feature components: `companies/components/CompanyFilters`, `CompanyFormDialog`, `companyForm` helpers, `CompanyGrid`.

### CompanyDetailPage (`/companies/:id/`, `pages/CompanyDetailPage.tsx`)
- Data: `getCompany(id)` and `getCompanyStats(id)` in parallel (`Promise.all`). If either fails, the page shows an error.
- Shows: logo (or initial), Active or Inactive badge, created date, stat cards (linked documents, quotes, sales orders, invoices), and contact and address blocks.
- Actions: Edit navigates to `/companies/?edit=<id>`; Delete navigates to `/companies/?delete=<id>`. This page has no dialogs of its own.
- Feature components: none.

### TaxesPage (`/taxes/`, `pages/TaxesPage.tsx`)
- Data: `GET /api/taxes/` with `page` and `q`. Search submits on the Search button; there is no debounce.
- Actions:
  - add (`POST`) and edit (`PUT`) through `TaxFormDialog`. Field errors show inline; other errors show as toasts;
  - toggle active (`POST .../toggle/`), with no confirmation;
  - delete (`DELETE`) behind a ConfirmDialog.
- Feature components: `taxes/components/TaxFormDialog`, `TaxTable`.

### AiSettingsPage (`/settings/ai/`, `pages/AiSettingsPage.tsx`)
- Data: `GET /api/ai-settings/`.
- Presets:
  - OpenAI: `https://api.openai.com/v1`, model `gpt-4o`;
  - OpenRouter: `https://openrouter.ai/api/v1`, model `openai/gpt-4o`;
  - Custom: both blank.
- Base URL is read-only unless the preset is Custom. Typing a URL re-detects the matching preset (matching ignores trailing slashes). In Custom mode, an exact preset URL switches the preset and makes the field read-only again; see section 12, item 52.
- API key: optional when a key is already saved. Leaving it blank keeps the saved key. A non-blank key is sent and then cleared from the form. The hint shows the masked key (`api_key_hint`).
- Actions: Save (`PUT /api/ai-settings/`); Cancel (link to `/products/`).
- Feature components: none.

### PrintTemplatesPage (`/settings/print-templates/`, `pages/PrintTemplatesPage.tsx`)
- Two in-page screens (not separate routes): a list of the four templates (quote, sales order, delivery note, invoice), and an editor for one of them.
- Data: all four templates load on mount in parallel (`GET /api/print-presets/?document_type=...`). Each row shows "Default" or "Customized" and a last-updated line.
- Editor:
  - Options tabs:
    - Columns: add standard or empty columns; toggle visibility; relabel; reorder; remove.
    - Sections: toggle header, customer, items, totals, payment status, terms, signature, footer; set the customer heading label.
    - Fields: document title and number prefix, plus company, document, customer, and totals fields.
    - Text blocks: up to 8 custom blocks, each with a title, placement, and content (max 2000 characters); reorderable.
  - Live A4 preview: `PrintDocument` with sample data from `features/print/samples` (`sampleModelFor`), scaled to fit the pane.
  - Save (`PUT`), Reset to default (`DELETE`, behind a ConfirmDialog), Back to list.
- Unsaved edits are dropped silently when going back to the list (section 12, item 10).
- Feature components: `print/components/PrintDocument`; `print/samples`; `print/print.css`. The option panels come from the local helper `pages/printTemplateOptionPanels.tsx`.

### printTemplateOptionPanels.tsx (helper, not a route)
- Exports `SectionsPanel`, `FieldsPanel`, `TextBlocksPanel`, and the type `UpdateDraft`.
- Holds static metadata: `SECTION_META`, `FIELD_GROUPS` (field ids such as `company.name`, `doc.title`, `customer.phone`, `totals.total`), `PLACEMENT_LABELS`, and `PLACEMENTS`.
- A field is skipped when the config has no entry for its id (`:205`).

---

## 11. Testing setup, type checking, lint

### Tests
- Run: `cd frontend && npm test` (runs `vitest run`). Watch mode: `npm run test:watch`.
- Config (`vitest.config.ts`): React plugin; `environment: 'jsdom'`; `globals: true`; `setupFiles: ['./src/test/setup.ts']`; `css: false`.
- Setup (`src/test/setup.ts`): imports `@testing-library/jest-dom` matchers. Polyfills `HTMLDialogElement.showModal` (sets `open`) and `close` (removes `open`, dispatches `close`) when missing.
- Existing tests: 2 files, 18 tests, both in `src/features/`:
  - `features/customers/components/CustomerFilterPicker.test.tsx`
  - `features/print/PrintLayer.test.tsx`
- Re-run for this review (2026-11-10): all 18 passed in about 4.4 s.
- No tests cover `src/api/*`, `src/auth/*`, `src/shared/*`, `src/components/ui/*`, `src/components/layout/*`, or `src/pages/*`.

### Type checking
- `npm run build` runs `tsc -b` first. `tsconfig.json` references `tsconfig.app.json` (includes `src/`) and `tsconfig.node.json` (includes only `vite.config.ts`).
- `vitest.config.ts` is in neither project, so `tsc` does not type-check it. ESLint does.
- To type-check without building: `npx tsc -p tsconfig.app.json --noEmit`. It passed on 2026-11-10.
- `tsconfig.app.json` sets `noUnusedLocals`, `noUnusedParameters`, `erasableSyntaxOnly`, `verbatimModuleSyntax`, and `allowImportingTsExtensions`. It does not set `strict`; TypeScript 6.0 defaults it to true, so strict checks apply (section 12, item 43).

### Lint
- Run: `npm run lint` (`eslint .`).
- Config (`eslint.config.js`): `globalIgnores(['dist'])`; for `**/*.{ts,tsx}`: `@eslint/js` recommended, `typescript-eslint` recommended (not type-aware), `react-hooks` flat recommended, `react-refresh` vite preset; browser globals.
- It passed on 2026-11-10: 106 files, 0 errors, 0 warnings.

---

## 12. Notes and gotchas

Ordered roughly by impact. Each item was confirmed in the code it cites. Backend behaviour is from the backend files cited.

### Bugs
1. **Undefined colour token `quotex-primary`.** `pages/CustomerDetailPage.tsx:351` uses `bg-quotex-primary/10 text-quotex-primary hover:bg-quotex-primary hover:text-quotex-surface`. The theme defines `primary` and has no `quotex-primary`, so the "+ New Quote" link gets no colour. The same undefined token is used in `features/customers/components/CustomerDocuments.tsx:172` and `CustomerTable.tsx:37,203,215`.
2. **Revert dialog copy is wrong for some documents.** `pages/SalesOrderDetailPage.tsx:319-327` says "All downstream documents (invoice and N delivery notes) will be permanently deleted" whenever any downstream document exists. With delivery notes but no invoice, it still mentions an invoice. With an invoice but no delivery notes, it reads "invoice and 0 delivery notes".
3. **Logout fails for an expired session.** `LogoutView` (`backend/views/api_auth_views.py:49-52`) does not set `permission_classes`. The project default is `IsAuthenticated` (`main/settings.py:98-100`), so an anonymous POST gets 403. The frontend then shows "Logout failed. Try again." (`AppLayout.tsx:193-200`) and the UI stays in the signed-in state until a reload (`SessionProvider.tsx:42-46` only updates state on success).
4. **Expired sessions are not handled globally.** `client.ts` has no interceptors, and nothing redirects to `/login` on a 401 or 403. Mid-session expiry produces per-page error toasts.
5. **Unknown API paths returned 200 HTML (fixed, F15).** `main/urls.py:43` catches every path with `serve_frontend`. Since F15, `serve_frontend` returns `404 {"detail": "Not found."}` as JSON for `api` and any `api/...` path (`main/frontend_views.py`, top of `serve_frontend`), so a mistyped API URL now fails instead of returning `index.html`. The API modules still do no response validation. The SPA fallback applies to missing `/assets/*` files (`main/frontend_views.py:61-64`), so a tab still running an old build after a rebuild receives `index.html` with status 200 for its old hashed bundle and cannot load the script.
6. **Edit Quote is always offered, but the backend now refuses edits to converted quotes (F12).** `pages/QuoteDetailPage.tsx:268-273` shows Edit for every quote. `update_quote` in `backend/services/quotes.py` (from line 98) refuses with 400 `{"detail": "Quote is locked because it has been converted. Revert the linked documents to edit it."}` when the quote has a sales order, a delivery note or an invoice; `delete_quote` (from line 130) refuses the same cases with its own two messages, so the two write paths now agree. Accepted quotes without linked documents can still be edited. The frontend still offers Edit for converted quotes, and the user only learns about the lock after submitting; hiding the button for converted quotes is a small frontend follow-up.
7. **A company logo cannot be removed.** `api/companies.ts` `toFormData` appends `logo` only when it is a `File`, so `logo: null` leaves the stored logo unchanged. No UI or client path clears it.
8. **ConfirmDialog never shows its `error` inline.** `ConfirmDialog.tsx:31-34` converts `error` into a non-deduplicated toast. Several pages pass `error` expecting inline text: `SalesOrderDetailPage.tsx:313`, `InvoiceDetailPage.tsx:380`, `DeliveryNoteDetailPage.tsx:354`, `QuoteDetailPage.tsx:292`, `CompaniesPage.tsx:321,359`. The message is only ever a toast.
9. **AsyncState's error state has no message.** `AsyncState.tsx:51-66` renders only the Retry button. The error text appears only as a toast.
10. **Unsaved print-template edits are discarded silently.** `pages/PrintTemplatesPage.tsx:210-215` (`backToList`) clears the draft with no confirmation, while the panels say "Changes remain in this draft until you save."
11. **Side effect inside a state updater (ToastProvider).** `ToastProvider.tsx:147-164` calls `setTimeout` and mutates `timersRef` inside the `setToasts` updater. StrictMode runs updaters twice in development, so the removal timer can be scheduled twice. This is harmless today because `removeToast` is idempotent, but it is fragile. A related issue: a `key` update (`ToastProvider.tsx:178-184`) reuses the existing toast but still schedules the new toast's auto-dismiss under an id that is never added, so the visible toast keeps only its original timer. No caller combines `key` with auto-dismiss today (the import progress toast is persistent).
12. **String comparison for money (latent).** `pages/CustomerDetailPage.tsx:305` picks the outstanding-balance colour with `stats.outstanding_balance !== '0.00'`. This works today because the backend's `money` payload helper always quantizes to two decimals (`backend/payloads/common.py:4-10`). Any other zero format, such as `"0"`, would show in the error colour.
13. **Dashboard charts need internet access.** `features/dashboard/components/usePlotlyCharts.ts:14` loads `https://cdn.plot.ly/plotly-2.35.2.min.js` at runtime. Plotly is not in `package.json` and is not bundled. Offline, the charts stay blank and the hook rejects with "Plotly failed to load". This matters for the packaged desktop build.
14. **Logo and other unhashed files are cached for a year.** `main/frontend_views.py:55-58` sets `immutable, max-age=31536000` on every file except `index.html`, including `logo/*.svg` copied from `public/`. A replaced logo will not show until the cache expires.
15. **A failed pdfjs load is cached forever.** `shared/compressUpload.ts:100-114` memoises the rejected promise in `workerReady`, so one failed worker import blocks PDF import until a reload.
16. **PDF pages can be dropped silently.** `shared/compressUpload.ts:139` does `continue` when a 2D context cannot be created. That page is missing from the output with no error.
17. **QuoteFormPage edit load hides the real error.** The boot effect's `catch` block (`QuoteFormPage.tsx:152-157`) replaces any failure with "Failed to load form data.". The two requests also run one after the other (`:114`, `:118`), not in parallel.

### Inconsistencies
18. **Money formatting differs across the code.** Shared `formatMoney` uses `toFixed(2)` with no grouping (`shared/format.ts:2-5`). `DashboardPage.tsx:13-15` has its own locale-grouped version. Many detail and list pages hard-code a `$` prefix (`InvoicesPage.tsx:261`, `InvoiceDetailPage.tsx:306-334`, `CustomerDetailPage.tsx:292-304`, `CompanyDetailPage.tsx:45`) regardless of locale.
19. **Filter UIs are inconsistent.** QuotesPage and SalesOrdersPage use feature filter components. DeliveryNotesPage and InvoicesPage write the filter markup inline. Search is debounced on Products (500 ms), Customers (350 ms), and Companies (300 ms), and submitted explicitly on Taxes.
20. **Post-save navigation differs.** QuoteFormPage create goes to the new quote's detail page. Edit goes to the quotes list (`QuoteFormPage.tsx:357-366`).
21. **Load-error presentation differs.** Most list pages toast and empty the list. AsyncState-based pages toast and show Retry. TaxesPage does not use AsyncState itself. It passes the error to `TaxTable`, which renders through AsyncState.
22. **Dialog APIs differ.** `TaxesPage` and `QuoteFormPage` pass `setForm` (a state setter) into `TaxFormDialog`, while `CustomerFormDialog` and `CompanyFormDialog` take per-field change callbacks.
23. **Hand-written dialog.** "Mark as Delivered" (`DeliveryNoteDetailPage.tsx:368-414`) is a fixed-position `div` with no `role="dialog"`, no Escape handling, and no focus trap or focus return. Its input has `autoFocus`, which is the only focus handling. Every other confirmation uses ConfirmDialog.
24. **Sales-order calls live in a sales-order module.** `api/salesOrders.ts` also holds the accept, unaccept, and `convert*` calls, which hit `/api/quotes/...`.
25. **Wire-name typo.** `manfacturer` is misspelt, but it is the backend field name and appears in every product, item, and extraction type. It is a contract. Do not rename it on the client alone.
26. **Duplicated helpers.** Two local `Icon` components (`layout/AppLayout.tsx:161`, `pages/DashboardPage.tsx:30`), and local `inputClass` and `textareaClass` in `ProductImportPage.tsx:37-40`.
27. **Companies warning leaves out delivery notes.** `CompaniesPage.tsx:328-330` sums quotes, sales orders, and invoices. `CompanyDeleteRestriction` has no delivery-note count, so linked delivery notes are not counted or reported. Delivery notes have no company foreign key. They reach a company through their sales order or quote (`backend/payloads/delivery_notes.py:27-30`), and the force path clears `company_profile` on the company's quotes, sales orders and invoices (`backend/services/companies.py:106-108`). Their company block then shows "No Company Recorded".
28. **Import sends every batch at once.** `ProductImportPage.tsx:135-155` uses `Promise.all` with no concurrency limit. Results are appended as each batch returns.
29. **Import error routing uses a regex.** `looksLikeSettingsError` (`ProductImportPage.tsx:81-84`) matches words such as "settings", "api key", or "model id" in the error text to decide whether to show the "Configure AI settings" action.
30. **Import file picker loses its selection.** The file input is unmounted when the stage switches to review and is remounted when going back to upload. The input then shows no file, but the `files` state still holds them and the Extract button stays enabled.
31. **Dashboard "Live Data" badge is static.** `DashboardPage.tsx:174-177` is fixed text. Nothing polls or refreshes. The persistent "No dashboard data available." info toast (`:46-50`) duplicates the AsyncState empty text.
32. **Customer "+ New Quote" does not pre-select the customer.** `CustomerDetailPage.tsx:349-354` links to `/quotes/add/`, and QuoteFormPage reads only the `:id` route parameter.
33. **Login redirect drops query and hash.** `LoginPage.tsx:22-23` keeps only `pathname`.
34. **Dead check in `parseErrors`.** A string `detail` returns on line 50, so the `k === 'detail'` check on line 55 (`QuoteFormPage.tsx:55`) can never run. The check on line 54 is live: it only matters when `detail` is an array.
35. **Non-standard comment markers.** `ProductImportPage.tsx:36` and `QuoteFormPage.tsx:44` begin with `ponytail:`. No other file in `src/` uses that convention.
36. **Hard-coded copy.** `QuoteDetailPage.tsx:281-284` shows a fixed "valid for 30 days" note on every quote.
37. **Icons and classes are inline everywhere.** There is no icon library; SVG paths are repeated across pages. Some pages also redefine input classes (`ProductImportPage.tsx:37-40`) instead of using `ui/classes.ts`.

### Dead code and unused exports
38. `listCustomerActions` (`api/customers.ts:107-111`) has no callers. The profile endpoint already returns the actions.
39. `fetchFactoryDefault` (`api/printTemplates.ts:102-106`) has no callers.
40. `createInvoiceFromSalesOrder`'s optional `deliveryNoteId` (`api/invoices.ts:115-120`) is never passed. SalesOrderDetailPage calls it with the sales order id only (`SalesOrderDetailPage.tsx:137`).
41. `animate-fade-out-down` (`index.css:59-61`) is defined but not used anywhere.
42. `frontend/README.md` is still the Vite React template text.

### Build and configuration
43. Strict mode is on, but only by default. Neither tsconfig sets `strict`, and TypeScript 6.0 defaults it to true, so `strictNullChecks` and `noImplicitAny` are enforced. Setting `"strict": true` explicitly would make this visible. Verified with a probe file compiled through a scratch tsconfig that extends `tsconfig.app.json`; the project was not modified. The TypeScript 6.0 source agrees: `getStrictOptionValue` (`frontend/node_modules/typescript/lib/typescript.js:22255`) returns `strict !== false` when a flag is unset.
44. `tsconfig.node.json` includes only `vite.config.ts`, so `vitest.config.ts` is not type-checked by `tsc -b`.
45. ESLint uses the non-type-aware `typescript-eslint` recommended set. The template README suggests type-aware rules, but they are not enabled.
46. `index.html:2` hard-codes `data-theme="light"`, and nothing switches themes. Dark mode is not implemented.
47. Tailwind is wired through `@tailwindcss/vite`. There is no PostCSS config and no `tailwind.config.*`. Theme changes go in `src/index.css`.
48. The Vite dev port is not pinned in `vite.config.ts`.
49. `frontend/dist/` is from an earlier build (last written 2026-10-24 12:43). It was not rebuilt for this document. Source files under `pages/` are older than that build.

### Working-tree state
50. `frontend/src/pages/LoginPage.tsx` has uncommitted changes (git status shows it as modified). This document describes the file as it is on disk.

### Added in review
51. **Preparation errors show as "Extraction failed."** `onExtract` (`ProductImportPage.tsx:172-176`) passes every error through `apiErrorMessage(err, 'Extraction failed.')`. The file preparation step (`prepareImportFiles`, called at `:124`, uses pdfjs and canvas) throws plain errors, and `parseApiError` returns the fallback for any non-axios error (`shared/apiError.ts:32-34`). A PDF over 3 MiB that pdfjs cannot open therefore shows only "Extraction failed.".
52. **Custom-mode Base URL becomes read-only when it matches a preset.** `AiSettingsPage.tsx:192-196` sets `readOnly={!isCustom}`, and `onChange` calls `setPreset(matchPreset(...))`. Typing an exact preset URL in Custom mode changes the preset, so the field becomes read-only mid-edit. The user has to click Custom again to keep typing.
