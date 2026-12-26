# Backend HTTP / API layer

Code documentation for the QuoteX Django REST API: routing, views, authentication and CSRF, error and pagination conventions, how the React SPA is served, the print-preset API, and the backend test suite.

**Scope.** Routing, the DRF adapters in `backend/views/`, the payload builders in `backend/payloads/`, the HTTP error handler in `backend/api_errors.py`, and the backend tests. See [backend-data-layer.md](backend-data-layer.md) for the shared service API.

**Conventions.** Paths are relative to the repository root. `[verified]` means the behaviour was reproduced by running the code against an in-memory test database. `[code]` means it was read from source only. Example JSON is illustrative: the keys match the code, the values are invented.

**Snapshot.** Service-layer implementation on `codex/service-layer`, including the review fix plan (`docs/ai-agent/FIX-PLAN.md`). The endpoint paths, view class names, and route names still identify the current adapters.

> **Line citations.** Citations of the form `api_*_views.py:N` (for example `api_tax_views.py:29`) refer to the pre-refactor view layout at commit `c584e50`, not to the current files. The behaviour they describe now lives in `backend/services/<domain>.py`, with response shapes in `backend/payloads/<domain>.py`. Citations of `main/`, `backend/print_presets/`, `backend/ai_crypto.py` and the OCR views (`api_product_import_views.py`, `api_ai_settings_views.py`) are unaffected.

---

## 1. Overview

### 1.1 Layout and style

- Django 5.2.3 with Django REST Framework 3.17.1 (`req.txt`). Routing starts in `main/urls.py`, which includes `backend/urls.py` at `/`.
- `backend/urls.py` imports each `backend/views/api_*_views.py` module and includes its `urlpatterns`. Workflow routes are spread across modules. For example, quote accept and convert-to-sales-order live in `api_sales_order_views.py`, and convert-to-invoice lives in `api_invoice_views.py`. Use the endpoint table in section 2 rather than the module names.
- Every endpoint is a DRF `APIView`. The ten business view modules read HTTP inputs, call `backend/services/` and serialize results with `backend/payloads/`.
- Services own business validation and transactions. Master data uses Django ModelForms. Quotes use `backend/services/_quote_input.py` for parsing and validation.
- `backend/api_errors.py` maps shared service exceptions to HTTP and delegates all other errors to DRF.
- Data is shared across the installation. Apart from print presets and AI settings, every query is global. There is no per-user ownership of records. [code]

### 1.2 Authentication and authorization

- Defaults in `main/settings.py:94-101` are `SessionAuthentication` and `IsAuthenticated`. Every endpoint therefore requires a logged-in session unless it overrides the defaults.
- The only override is `LoginView` (`backend/views/api_auth_views.py:26-28`), which uses `AllowAny` and the custom `SessionCSRF` class.
- No custom permission classes, object-level permissions, throttle classes or DRF pagination classes exist. The only `permission_classes` in the code is `AllowAny` on `LoginView`, which is a built-in class.
- Unauthenticated requests get **403**, not 401, with `{"detail": "Authentication credentials were not provided."}`. `SessionAuthentication` has no `authenticate_header`, so DRF maps `NotAuthenticated` to 403. [verified]
- Only print presets and AI settings are filtered by `request.user`. Every other query is global.

### 1.3 Session, login and CSRF

- **Login** (`POST /api/auth/login/`). `SessionCSRF` (`api_auth_views.py:15-23`) calls `enforce_csrf` on every request. DRF skips CSRF for anonymous callers by default, so this override is what protects the login POST itself. A missing token returns 403. [code; covered by `ApiAuthTests`]
- **Bootstrap token.** `GET /api/auth/me/` is wrapped in `ensure_csrf_cookie` (`api_auth_views.py:55`), which sets the `csrftoken` cookie. This also happens for anonymous callers. The SPA's auth module calls it (`frontend/src/api/auth.ts:15`). [verified: the anonymous request sets the cookie and returns 403]
- **Authenticated writes.** DRF's `SessionAuthentication` enforces CSRF on every unsafe method (POST, PUT, PATCH, DELETE). A missing or wrong token returns 403 `{"detail": "CSRF Failed: <reason>"}`. [code]
- **SPA client.** `frontend/src/api/client.ts:3-6` uses axios with `withCredentials: true`, `xsrfCookieName: 'csrftoken'` and `xsrfHeaderName: 'X-CSRFToken'`.
- **Session lifetime.** A truthy `remember_me` sets the session expiry to 14 days (1,209,600 seconds). Otherwise `set_expiry(0)` ends the session when the browser closes. The check is a plain truthiness test, so the string `"false"` also counts as true. [verified: `"false"` gives a 14-day session]
- **Cookies.** The settings do not set `SESSION_COOKIE_SECURE` or `CSRF_COOKIE_SECURE`. The app runs over plain HTTP on 127.0.0.1.
- **CORS** (`django-cors-headers`, `main/settings.py:116-126`). In development the allowed origins are `http://localhost:5173`, `http://127.0.0.1:5173`, and the local API origin unless the port is 5173. In a frozen build the only origin is `LOCAL_URL` (`http://127.0.0.1:<QUOTEX_PORT>`). Credentials are allowed. `CSRF_TRUSTED_ORIGINS` uses the same list.
- **Dev proxy.** `frontend/vite.config.ts` proxies `/api`, `/admin`, `/static` and `/media` to `127.0.0.1:8000`, so the browser sees a single origin.

### 1.4 Requests and responses

- **Parsers.** DRF handles JSON, form-encoded bodies and multipart. Companies accept logo uploads. Tax writes accept multipart fields.
- **Renderers.** DRF defaults, including `BrowsableAPIRenderer`. The settings do not override it, so a browser sending `Accept: text/html` gets the browsable API.
- **IDs.** Path IDs are integers (`<int:...>`). A non-integer segment matches no API route and falls through to the SPA catch-all (section 1.7).
- **Dates.** Query filters take `YYYY-MM-DD`. A malformed date is silently ignored, so that filter does nothing. [verified]
- **Money and rates.** Serialized as strings. Most payloads use `money()` (two decimals) and `rate()` (four). Quote item, product and sales-order item payloads call `str()` on the stored Decimal instead. Django quantizes DecimalFields on read, so those values also have two places. Some aggregate fields are JSON numbers, for example `percentage`, `profit_margin`, `total_revenue` and the company stats totals. [code]
- **Timestamps.** ISO-8601 from `isoformat()`. `USE_TZ=True` and `TIME_ZONE='UTC'`.
- **Spelling.** The field `manfacturer` (sic) appears in every product and document payload and in the product form. Clients must use that spelling.
- **Method not allowed.** DRF returns 405 `{"detail": "Method \"PUT\" not allowed."}` when a route does not define the method. For example, the sales-order detail route only accepts GET (section 3.8).

### 1.5 Error format

| Situation | Status | Body |
|---|---|---|
| Form validation (ModelForm) | 400 | `{"<field>": ["message", ...]}`. Non-field errors use the key `__all__` (products) or `non_field_errors` (import commit rows). |
| Business rule (delete guard, duplicate, wrong state) | 400 | `{"detail": "message"}` |
| Quote line-item problem | 400 | `{"items": ["Item N: ..."]}` (1-based N) |
| Quote customer, company or tax problem | 400 | `{"customer": [...]}`, `{"company_profile": [...]}` or `{"tax_profile": [...]}` |
| Company delete blocked by linked documents | 409 | `{"detail": "...", "code": "restricted", "stats": {"quotes": n, "sales_orders": n, "invoices": n}}`. This is the only 409 in the API. |
| Print template schema invalid | 400 | `{"detail": "Invalid print template configuration.", "errors": ["..."]}` |
| Print template request malformed | 400 | `{"detail": "..."}` |
| AI provider failure during product extraction | 502 | `{"detail": "..."}` |
| Not logged in | 403 | `{"detail": "Authentication credentials were not provided."}` |
| CSRF failure | 403 | `{"detail": "CSRF Failed: <reason>"}` |
| Object not found (`get_object_or_404`) | 404 | `{"detail": "No <Model> matches the given query."}`, for example `No Company matches the given query.` [verified] |
| Unhandled exception | 500 | Django's HTML error page, not JSON. Known cases are in section 7. |

The SPA's error parser (`frontend/src/shared/apiError.ts`) reads `detail` strings and field arrays, and maps `__all__` and `non_field_errors` to plain messages. [code]

Unknown state-transition targets return **404**. Invalid states on existing records return **400**. An array body sent to a body-consuming service endpoint returns **400** with `{"detail": "Request body must be a JSON object."}`.

### 1.6 Pagination

- Views read `?page=N`. Services use Django’s paginator and return a `Page`. A non-integer page returns page 1, and a page past the end returns the last page.
- Page sizes are **10** for taxes, products and sales documents, **9** for companies and **8** for customers. The constants live in the respective service modules.
- Envelope keys are `count`, `page`, `num_pages`, `page_size`, `has_next`, `has_previous`, `start_index`, `end_index`, and `results`.
- Lists echo their filter inputs, for example `customer`, `status`, `date_from`, `date_to` and `search`.
- Not paginated: the quote customer and product selectors (capped at 50 results), quote form options, customer actions, customer profile documents, and the line items inside delivery-note and invoice details.

### 1.7 How the SPA is served

Route order in `main/urls.py:19-44`:

1. `admin/`: the Django admin, using Django session auth, not DRF.
2. `''`: includes `backend.urls`, which owns everything under `/api/`.
3. `media/<path>`: `django.views.static.serve` from `MEDIA_ROOT`. **No authentication.** Uploaded company logos are reachable by anyone who can reach the server. [code; a missing file returns 404 anonymously, so the route is reachable without a session]
4. DEBUG only: `static(settings.STATIC_URL)` (`main/urls.py:31-32`). Otherwise `static/<path>` is served from `STATIC_ROOT`.
5. `''` and `<path:catch>`: `serve_frontend` (`main/frontend_views.py:34`). It comes last so nothing above is shadowed.

`serve_frontend` behaviour:

- Returns 404 with a build hint when `FRONTEND_DIST_DIR` is not a directory.
- Resolves `dist / catch` and returns 404 for anything outside `dist` (traversal guard).
- Serves real files with a MIME type from `mimetypes`. Any file other than `index.html` gets `Cache-Control: public, max-age=31536000, immutable`. `index.html` gets no explicit cache header. The code comment says "never cache", but the code only omits the immutable header. [code]
- Otherwise returns `index.html` with status **200**. It has no method restriction. [code]

Consequences:

- Unknown `/api/...` paths return **200 `text/html`** (the SPA shell) instead of a JSON 404. [verified: `GET /api/does-not-exist/`]
- A non-integer ID such as `/api/products/abc/` gets the same treatment. [verified]
- Under DEBUG, the `/static/` route from step 4 returns **500**, because `static()` is called without `document_root`. [verified: `/static/admin/css/base.css` and a missing file both returned 500 through the URL resolver.] `manage.py runserver`, which `run.ps1` uses, wraps the app in `StaticFilesHandler`, which serves `/static/` before URL routing runs. There the same request returns 200 (from Django's `StaticFilesHandler` source; not reproduced here, because a live server would read `db.sqlite3`). The bug only shows with another server or the test client in DEBUG mode.

Where the built frontend lives and how it is run:

- `FRONTEND_DIST_DIR` is `frontend/dist` in development and `<runtime>/frontend_dist` in a frozen build (`main/settings.py:200-205`).
- Development: `run.ps1` starts `python manage.py runserver` on port 8000 and `npm run dev` (Vite) on port 5173. Vite proxies API calls to Django.
- Packaged: `launcher.py:473` runs Waitress on `127.0.0.1:QUOTEX_PORT` (default 8000) with DEBUG off and `ALLOWED_HOSTS` set to `127.0.0.1` and `localhost`.

---

## 2. Endpoint reference

Paths are relative to the repository root. "Session" means a logged-in session is required (the default `IsAuthenticated`). Unsafe methods (POST, PUT, PATCH, DELETE) also need a valid CSRF token (section 1.3). Each row gives the view class and its definition line; method-level line numbers are in section 3.

| # | Method | URL path | View (path:line) | Auth | Purpose |
|---|---|---|---|---|---|
| 1 | POST | /api/auth/login/ | `LoginView` (backend/views/api_auth_views.py:26) | None (AllowAny), CSRF enforced | Authenticate and start a session |
| 2 | POST | /api/auth/logout/ | `LogoutView` (backend/views/api_auth_views.py:49) | Session | End the session |
| 3 | GET | /api/auth/me/ | `MeView` (backend/views/api_auth_views.py:56) | Session | Current user; sets the `csrftoken` cookie |
| 4 | GET | /api/taxes/ | `TaxListCreateView` (backend/views/api_tax_views.py:11) | Session | List tax profiles (search, paginated) |
| 5 | POST | /api/taxes/ | `TaxListCreateView` (backend/views/api_tax_views.py:11) | Session | Create a tax profile |
| 6 | PUT | /api/taxes/<id>/ | `TaxDetailView` (backend/views/api_tax_views.py:23) | Session | Update a tax profile |
| 7 | PATCH | /api/taxes/<id>/ | `TaxDetailView` (backend/views/api_tax_views.py:23) | Session | Same as PUT (no partial update) |
| 8 | DELETE | /api/taxes/<id>/ | `TaxDetailView` (backend/views/api_tax_views.py:23) | Session | Delete unless quotes use it |
| 9 | POST | /api/taxes/<id>/toggle/ | `TaxToggleView` (backend/views/api_tax_views.py:34) | Session | Flip `is_active` |
| 10 | GET | /api/customers/ | `CustomerListCreateView` (backend/views/api_customer_views.py:11) | Session | List customers (search, ordering, paginated) |
| 11 | POST | /api/customers/ | `CustomerListCreateView` (backend/views/api_customer_views.py:11) | Session | Create a customer |
| 12 | GET | /api/customers/<id>/profile/ | `CustomerProfileView` (backend/views/api_customer_views.py:38) | Session | Stats, documents and actions for one customer |
| 13 | GET | /api/customers/<id>/actions/ | `CustomerActionListCreateView` (backend/views/api_customer_views.py:43) | Session | List follow-up actions |
| 14 | POST | /api/customers/<id>/actions/ | `CustomerActionListCreateView` (backend/views/api_customer_views.py:43) | Session | Create a follow-up action |
| 15 | PATCH | /api/customers/<id>/actions/<aid>/ | `CustomerActionDetailView` (backend/views/api_customer_views.py:53) | Session | Partial update of an action |
| 16 | DELETE | /api/customers/<id>/actions/<aid>/ | `CustomerActionDetailView` (backend/views/api_customer_views.py:53) | Session | Delete an action |
| 17 | PUT | /api/customers/<id>/ | `CustomerDetailView` (backend/views/api_customer_views.py:24) | Session | Update a customer (full validation) |
| 18 | PATCH | /api/customers/<id>/ | `CustomerDetailView` (backend/views/api_customer_views.py:24) | Session | Partial update (merges provided fields) |
| 19 | DELETE | /api/customers/<id>/ | `CustomerDetailView` (backend/views/api_customer_views.py:24) | Session | Delete unless quotes exist |
| 20 | GET | /api/companies/ | `CompanyListCreateView` (backend/views/api_company_views.py:11) | Session | List company profiles (search, status, paginated) |
| 21 | POST | /api/companies/ | `CompanyListCreateView` (backend/views/api_company_views.py:11) | Session | Create a company (JSON or multipart) |
| 22 | GET | /api/companies/<id>/stats/ | `CompanyStatsView` (backend/views/api_company_views.py:24) | Session | Document counts and totals |
| 23 | GET | /api/companies/<id>/ | `CompanyDetailView` (backend/views/api_company_views.py:29) | Session | Read a company |
| 24 | PUT | /api/companies/<id>/ | `CompanyDetailView` (backend/views/api_company_views.py:29) | Session | Update (JSON or multipart) |
| 25 | PATCH | /api/companies/<id>/ | `CompanyDetailView` (backend/views/api_company_views.py:29) | Session | Same as PUT |
| 26 | DELETE | /api/companies/<id>/ | `CompanyDetailView` (backend/views/api_company_views.py:29) | Session | Delete; 409 if linked, `?force=1` unlinks first |
| 27 | POST | /api/products/import/extract/ | `ProductImportExtractView` (backend/views/api_product_import_views.py:141) | Session + saved AI settings | Upload PDFs or images and extract products with the AI provider (no writes) |
| 28 | POST | /api/products/import/commit/ | `ProductImportCommitView` (backend/views/api_product_import_views.py:206) | Session | Create many products atomically |
| 29 | GET | /api/products/ | `ProductListCreateView` (backend/views/api_product_views.py:12) | Session | List products (search, paginated) |
| 30 | POST | /api/products/ | `ProductListCreateView` (backend/views/api_product_views.py:12) | Session | Create a product |
| 31 | POST | /api/products/bulk-delete/ | `ProductBulkDeleteView` (backend/views/api_product_views.py:39) | Session | Delete several products and report the blocked ones |
| 32 | GET | /api/products/<id>/ | `ProductDetailView` (backend/views/api_product_views.py:24) | Session | Read a product |
| 33 | PUT | /api/products/<id>/ | `ProductDetailView` (backend/views/api_product_views.py:24) | Session | Update (full validation) |
| 34 | PATCH | /api/products/<id>/ | `ProductDetailView` (backend/views/api_product_views.py:24) | Session | Same as PUT |
| 35 | DELETE | /api/products/<id>/ | `ProductDetailView` (backend/views/api_product_views.py:24) | Session | Delete unless used on a quote |
| 36 | GET | /api/dashboard/ | `DashboardView` (backend/views/api_dashboard_views.py:9) | Session | Counts, revenue and two chart series |
| 37 | GET | /api/quotes/ | `QuoteListCreateView` (backend/views/api_quote_views.py:15) | Session | List quotes (customer and date filters, paginated) |
| 38 | POST | /api/quotes/ | `QuoteListCreateView` (backend/views/api_quote_views.py:15) | Session | Create a quote with items |
| 39 | GET | /api/quotes/form-options/ | `QuoteFormOptionsView` (backend/views/api_quote_views.py:44) | Session | Dropdown data for the quote form |
| 40 | GET | /api/quotes/selectors/customers/ | `QuoteCustomerSelectorView` (backend/views/api_quote_views.py:49) | Session | Customer search (max 50) |
| 41 | GET | /api/quotes/selectors/products/ | `QuoteProductSelectorView` (backend/views/api_quote_views.py:56) | Session | Product search (max 50) |
| 42 | GET | /api/quotes/<id>/ | `QuoteDetailView` (backend/views/api_quote_views.py:30) | Session | Quote detail |
| 43 | PUT | /api/quotes/<id>/ | `QuoteDetailView` (backend/views/api_quote_views.py:30) | Session | Replace a quote and its items |
| 44 | PATCH | /api/quotes/<id>/ | `QuoteDetailView` (backend/views/api_quote_views.py:30) | Session | Same as PUT |
| 45 | DELETE | /api/quotes/<id>/ | `QuoteDetailView` (backend/views/api_quote_views.py:30) | Session | Delete unless converted |
| 46 | GET | /api/sales-orders/ | `SalesOrderListView` (backend/views/api_sales_order_views.py:12) | Session | List sales orders (filters, paginated) |
| 47 | GET | /api/sales-orders/<id>/ | `SalesOrderDetailView` (backend/views/api_sales_order_views.py:22) | Session | Sales order detail (GET only) |
| 48 | POST | /api/sales-orders/<id>/fulfill/ | `SalesOrderFulfillView` (backend/views/api_sales_order_views.py:27) | Session | confirmed to fulfilled |
| 49 | POST | /api/sales-orders/<id>/unfulfill/ | `SalesOrderUnfulfillView` (backend/views/api_sales_order_views.py:33) | Session | fulfilled to confirmed |
| 50 | POST | /api/sales-orders/<id>/revert-to-quote/ | `SalesOrderRevertToQuoteView` (backend/views/api_sales_order_views.py:55) | Session | Delete the order and its downstream documents |
| 51 | POST | /api/quotes/<id>/accept/ | `QuoteAcceptView` (backend/views/api_sales_order_views.py:39) | Session | Mark quote accepted (informational) |
| 52 | POST | /api/quotes/<id>/unaccept/ | `QuoteUnacceptView` (backend/views/api_sales_order_views.py:44) | Session | Mark quote active |
| 53 | POST | /api/quotes/<id>/convert-to-sales-order/ | `QuoteConvertToSalesOrderView` (backend/views/api_sales_order_views.py:49) | Session | Create a sales order from a quote |
| 54 | GET | /api/delivery-notes/ | `DeliveryNoteListView` (backend/views/api_delivery_note_views.py:12) | Session | List delivery notes (filters, paginated) |
| 55 | GET | /api/delivery-notes/<id>/ | `DeliveryNoteDetailView` (backend/views/api_delivery_note_views.py:24) | Session | Delivery note detail |
| 56 | POST | /api/sales-orders/<id>/create-delivery-note/ | `SalesOrderCreateDeliveryNoteView` (backend/views/api_delivery_note_views.py:29) | Session | Create a delivery note from an order |
| 57 | POST | /api/quotes/<id>/convert-to-delivery-note/ | `QuoteConvertToDeliveryNoteView` (backend/views/api_delivery_note_views.py:47) | Session | Create a delivery note straight from a quote |
| 58 | POST | /api/delivery-notes/<id>/deliver/ | `DeliveryNoteDeliverView` (backend/views/api_delivery_note_views.py:35) | Session | pending to delivered (optional `received_by`) |
| 59 | POST | /api/delivery-notes/<id>/undeliver/ | `DeliveryNoteUndeliverView` (backend/views/api_delivery_note_views.py:42) | Session | delivered to pending |
| 60 | POST | /api/delivery-notes/<id>/revert/ | `DeliveryNoteRevertView` (backend/views/api_delivery_note_views.py:53) | Session | Delete the note and its invoices |
| 61 | GET | /api/invoices/ | `InvoiceListView` (backend/views/api_invoice_views.py:12) | Session | List invoices (filters, paginated) |
| 62 | GET | /api/invoices/<id>/ | `InvoiceDetailView` (backend/views/api_invoice_views.py:22) | Session | Invoice detail |
| 63 | POST | /api/sales-orders/<id>/create-invoice/ | `SalesOrderCreateInvoiceView` (backend/views/api_invoice_views.py:27) | Session | Invoice a sales order (optional delivery note) |
| 64 | POST | /api/delivery-notes/<id>/create-invoice/ | `DeliveryNoteCreateInvoiceView` (backend/views/api_invoice_views.py:36) | Session | Invoice from a delivery note |
| 65 | POST | /api/quotes/<id>/convert-to-invoice/ | `QuoteConvertToInvoiceView` (backend/views/api_invoice_views.py:42) | Session | Invoice straight from a quote |
| 66 | POST | /api/invoices/<id>/revert/ | `InvoiceRevertView` (backend/views/api_invoice_views.py:48) | Session | Delete an invoice |
| 67 | POST | /api/invoices/<id>/mark-paid/ | `InvoiceMarkPaidView` (backend/views/api_invoice_views.py:54) | Session | unpaid to paid, with payment fields |
| 68 | POST | /api/invoices/<id>/mark-unpaid/ | `InvoiceMarkUnpaidView` (backend/views/api_invoice_views.py:67) | Session | paid to unpaid, clears payment fields |
| 69 | GET | /api/ai-settings/ | `AISettingsView` (backend/views/api_ai_settings_views.py:64) | Session | Read the user's AI provider settings (key masked) |
| 70 | PUT | /api/ai-settings/ | `AISettingsView` (backend/views/api_ai_settings_views.py:64) | Session | Save the user's AI provider settings |
| 71 | GET | /api/print-presets/?document_type=X | `PrintTemplateView` (backend/views/api_print_preset_views.py:19) | Session | Effective template (saved or factory) |
| 72 | PUT | /api/print-presets/ | `PrintTemplateView` (backend/views/api_print_preset_views.py:19) | Session | Save a customization |
| 73 | DELETE | /api/print-presets/?document_type=X | `PrintTemplateView` (backend/views/api_print_preset_views.py:19) | Session | Reset to the factory default |
| 74 | GET | /api/print-presets/factory-default/?document_type=X | `PrintPresetFactoryDefaultView` (backend/views/api_print_preset_views.py:36) | Session | Built-in template (read-only) |

74 method-level endpoints across 51 URL patterns. Route list generated from the resolved Django URL configuration.

Non-API routes served by the same Django app:

| Route | Handler | Auth | Purpose |
|---|---|---|---|
| `/admin/` | Django admin (`main/urls.py:20`) | Django admin login | Admin site, not DRF |
| `/media/<path>` | `django.views.static.serve` (`main/urls.py:23-24`) | None | User uploads from `MEDIA_ROOT` |
| `/static/<path>` | `django.views.static.serve` (`main/urls.py:31-37`) | None | Collected static files (broken in DEBUG, see 1.7) |
| `/` and `/<path:catch>` | `serve_frontend` (`main/frontend_views.py:34`) | None | React SPA and its assets |

---

## 3. Endpoint details

Each subsection gives the handler (method line), auth, request, successful response, error cases and side effects. Shared response shapes are defined once in 3.0.

### 3.0 Shared response shapes

Field lists are exact. Values are illustrative. Placeholders in angle brackets stand for nested objects described below.

**Paginated list envelope.** Keys as listed in 1.6, plus `results`:

```json
{
  "count": 23, "page": 2, "num_pages": 3, "page_size": 10,
  "has_next": true, "has_previous": true, "start_index": 11, "end_index": 20,
  "results": ["<row>"]
}
```

**Customer brief** (`customer_brief`, `backend/payloads/common.py`): `{"id", "name", "phone"}`.

**Company brief** (`company_brief`, `backend/payloads/common.py`): `{"id", "name", "email", "phone", "tax_code", "city", "full_address"}`, or `null` when there is no company.

**Tax brief** (`tax_brief`, `backend/payloads/common.py`): `{"id", "name", "rate", "percentage", "is_active"}`, or `null`.

**Product brief, quote variant** (`product_brief`, `backend/payloads/common.py`): `{"id", "name", "model_number", "manfacturer", "cost_price", "selling_price", "price"}`. This variant exposes cost price. Quote items and the quote product selector use it.

**Product brief, document variant** (`product_document_brief`, `backend/payloads/common.py`): `{"id", "name", "model_number", "manfacturer"}`. No cost fields.

**Quote list row** (`quote_list_payload`, `backend/payloads/quotes.py`):

```json
{"id": 12, "customer": "<customer brief>", "quote_date": "2026-11-10T09:00:00+00:00",
 "created_at": "2026-11-10T09:00:00+00:00", "total": "46.00", "status": "active"}
```

**Quote detail** (`quote_detail_payload`, `backend/payloads/quotes.py`). Returned by quote GET, PUT, PATCH, accept, unaccept and revert-to-quote:

```json
{
  "id": 12,
  "customer": "<customer brief>",
  "company": null,
  "tax_profile": {"id": 2, "name": "VAT", "rate": "0.1500", "percentage": 15.0, "is_active": true},
  "status": "active",
  "sales_order": null,
  "delivery_notes": [{"id": 7, "delivery_number": "DN-2026-0001", "status": "pending"}],
  "invoices": [{"id": 9, "invoice_number": "INV-2026-0001", "status": "unpaid"}],
  "tax_rate": "0.1500",
  "effective_tax_rate": "0.1500",
  "effective_tax_rate_percentage": 15.0,
  "tax_display_name": "VAT",
  "quote_date": "2026-11-10T09:00:00+00:00",
  "created_at": "2026-11-10T09:00:00+00:00",
  "items": [{
    "id": 30, "product": "<quote-variant product brief>",
    "unit_price": "20.00", "cost_price": "10.00", "quantity": 2, "total_price": "40.00",
    "item_cost_total": "20.00", "item_profit": "20.00", "item_profit_margin": 50.0
  }],
  "subtotal": "40.00", "tax_amount": "6.00", "total": "46.00",
  "total_cost": "20.00", "total_profit": "20.00", "profit_margin_percentage": 50.0
}
```

When converted, `sales_order` is `{"id", "order_number"}`. The `effective_tax_rate*` and `tax_display_name` values come from model methods.

**Sales order list row** (`sales_order_list_payload`, `backend/payloads/sales_orders.py`): `{"id", "order_number", "quote": {"id"}, "customer", "status", "created_at", "total"}`.

**Sales order detail** (`sales_order_detail_payload`, `backend/payloads/sales_orders.py`):

`{"id", "order_number", "quote": {"id", "quote_date"}, "customer", "company", "tax_profile", "tax_rate", "effective_tax_rate", "effective_tax_rate_percentage", "tax_display_name", "status", "created_at", "items": [{"id", "product": <document-variant brief>, "unit_price", "quantity", "total_price"}], "delivery_notes": [{"id", "delivery_number", "status"}], "invoice": {"id", "invoice_number", "status"} or null, "subtotal", "tax_amount", "total"}`

Items carry no cost fields. [verified by test]

**Delivery note list row** (`delivery_note_list_payload`, `backend/payloads/delivery_notes.py`): `{"id", "delivery_number", "sales_order": {"id", "order_number"} or null, "quote": {"id"} or null, "customer", "status", "delivery_date", "created_at"}`.

**Delivery note detail** (`delivery_note_detail_payload`, `backend/payloads/delivery_notes.py`): the same fields plus `company`, `received_by`, `items: [{"id", "product": <document-variant brief>, "quantity"}]` (no prices) and `invoices: [{"id", "invoice_number", "status"}]`.

**Invoice list row** (`invoice_list_payload`, `backend/payloads/invoices.py`): `{"id", "invoice_number", "sales_order": {"id", "order_number"} or null, "quote": {"id"} or null, "customer", "status", "total", "created_at"}`.

**Invoice detail** (`invoice_detail_payload`, `backend/payloads/invoices.py`): `{"id", "invoice_number", "sales_order", "quote", "delivery_note": {"id", "delivery_number"} or null, "customer", "company", "tax_profile", "tax_rate", "effective_tax_rate", "effective_tax_rate_percentage", "tax_display_name", "status", "paid_at", "payment_method", "payment_reference", "created_at", "items": [{"id", "product": <document-variant brief>, "unit_price", "quantity", "total_price"}], "subtotal", "tax_amount", "total"}`. Prices use `money()` (two decimals). No cost fields. [verified by test]

**Customer** (`customer_brief`, `backend/payloads/common.py`): `{"id", "name", "phone"}`.

**Customer action** (`customer_action_payload`, `backend/payloads/customers.py`): `{"id", "title", "note", "done", "due_date": "YYYY-MM-DD" or null, "created_at", "updated_at"}`.

**Company** (`company_payload`, `backend/payloads/companies.py`): `{"id", "name", "email", "phone", "tax_code", "commercial_registration", "terms", "street", "building", "area", "post_code", "add_no", "country", "city", "short_address", "website", "logo": "<url>" or null, "is_active"}`.

**Tax** (`tax_payload`, `backend/payloads/taxes.py`): `{"id", "name", "rate", "percentage", "description", "is_active", "created_at"}`. `rate` is `str(Decimal)`. A create returns the form value (`"0.1"`), while later reads return the stored value (`"0.1000"`). [verified]

**Product** (`product_payload`, `backend/payloads/products.py`): `{"id", "name", "description", "product_type", "manfacturer", "model_number", "cost_price", "selling_price", "profit_margin" (float), "profit_amount"}`.

**Dashboard** (`DashboardView`): `{"total_quotes", "total_products", "total_customers", "total_revenue" (float), "revenue_chart": {"labels": [6 month abbreviations], "values": [6 floats]}, "sales_chart": {"labels", "values"}, "last_updated"}`.

**User** (`_user_payload`, `api_auth_views.py:11`): `{"id", "username"}`.

**AI settings** (`_payload`, `api_ai_settings_views.py:22`): `{"base_url", "model_id", "has_api_key", "api_key_hint"}`.

**Print template** (`print_template_payload`, `backend/payloads/print_templates.py`): `{"document_type", "config", "is_factory", "config_version", "id", "created_at", "updated_at"}`. For the factory default, `is_factory` is `true` and `id`, `created_at` and `updated_at` are `null`.

### 3.1 Auth

**POST /api/auth/login/**: `LoginView.post` (`backend/views/api_auth_views.py:30`)

- Auth: none. CSRF is enforced by `SessionCSRF`.
- Request body: `username`, `password` (a missing value becomes `""`, so authentication fails), `remember_me` (optional; truthy means 14 days).
- 200: `{"id", "username"}`. Calls `django.contrib.auth.login`, which rotates the session key, then sets the expiry.
- 400: `{"detail": "Invalid username or password."}`.
- 403: missing or wrong CSRF token.
- A JSON array body raises `AttributeError` at `request.data.get` (`api_auth_views.py:33`) and returns 500. [verified]
- No rate limiting or lockout exists (section 7).

**POST /api/auth/logout/**: `LogoutView.post` (`api_auth_views.py:50`)

- Auth: session and CSRF. Anonymous callers get 403 [verified].
- Body: none. 204, no body. Calls `logout()`, which flushes the session.

**GET /api/auth/me/**: `MeView.get` (`api_auth_views.py:57`)

- Auth: session. Anonymous callers get 403 [verified], and the `csrftoken` cookie is still set.
- 200: user payload.

### 3.2 Taxes

**GET /api/taxes/**: `TaxListCreateView.get` (`backend/views/api_tax_views.py:12`)

- Query: `q` or `search` (icontains on `name` and `description`), `page`. Ordering: `-is_active`, then `name`.
- 200: paginated envelope with tax payloads and `page_size: 10`.

**POST /api/taxes/**: `TaxListCreateView.post` (`api_tax_views.py:18`)

- Body: `name`, `rate` (decimal between 0 and 1 with at most four places), `description`, `is_active`.
- Omitted `is_active` defaults to active on create and preserves the existing value on update.
- 201: tax payload.
- 400: field errors for an invalid rate or missing fields. Rates are decimal fractions from 0 to 1 with at most four decimal places.

**PUT /api/taxes/<id>/**: `TaxDetailView.put` (`api_tax_views.py:24`)

- Same body and validation as create, applied to an existing row. A missing `is_active` sets it to `False`.
- 200: tax payload. 400: field errors. 404: unknown id.

**PATCH /api/taxes/<id>/**: `TaxDetailView.patch` (`api_tax_views.py:80`) calls `put`.

- A partial body fails. `{"name": "X"}` returns `{"rate": ["This field is required."]}`. [verified]

**DELETE /api/taxes/<id>/**: `TaxDetailView.delete` (`api_tax_views.py:29`)

- 400: `{"detail": "Cannot delete tax profile \"<name>\" because it is used on quotes."}` when any quote references the tax.
- Otherwise 204. Sales orders and invoices that reference the tax are not checked. Their FK is `SET_NULL`, so the tax is detached from them silently. [verified: the sales order's `tax_profile_id` became null and its `tax_rate` snapshot was kept]
- 404: unknown id.

**POST /api/taxes/<id>/toggle/**: `TaxToggleView.post` (`api_tax_views.py:35`)

- No body. Flips `is_active` and saves with `update_fields=["is_active", "updated_at"]`.
- 200: tax payload. 404: unknown id.

### 3.3 Customers

**GET /api/customers/**: `CustomerListCreateView.get` (`backend/views/api_customer_views.py:12`)

- Query: `search` (icontains on `name` or `phone`); `ordering` as `name`, `phone` or `id`, with a leading `-` for descending. An unknown field falls back to `name` ascending. `page`.
- 200: envelope with `page_size: 8` and customer payloads.

**POST /api/customers/**: `CustomerListCreateView.post` (`api_customer_views.py:19`)

- Body: `name` (required; the form strips whitespace, so a blank name fails the required check), `phone` (optional).
- 201: customer payload. 400 for a blank name: `{"name": ["This field is required."]}` [verified]. No test covers this on POST. `test_put_rejects_blank_name` covers PUT.

**PUT /api/customers/<id>/**: `CustomerDetailView.put` (`api_customer_views.py:25`)

- Full validation through `customer_form`. 200, 400 or 404.

**PATCH /api/customers/<id>/**: `CustomerDetailView.patch` (`api_customer_views.py:29`)

- Partial update merges the provided `name` and `phone` with the current values. 200, 400 or 404.

**DELETE /api/customers/<id>/**: `CustomerDetailView.delete` (`api_customer_views.py:33`)

- The customer is fetched twice (lines 102-103). This is harmless but redundant.
- 400: `{"detail": "Cannot delete customer \"<name>\" because they have associated quotes."}` when any quote references the customer.
- Otherwise 204. `CustomerAction` rows cascade.
- Customer deletion also returns 400 when a sales order or invoice references the customer.

**GET /api/customers/<id>/profile/**: `CustomerProfileView.get` (`api_customer_views.py:39`)

- 200: `{"customer", "stats", "documents", "actions"}`.
  - `stats`: `total_documents` (quotes + sales orders + delivery notes + invoices), `quotes: {count, total}`, `sales_orders: {count, total}`, `delivery_notes: {count, delivered}`, `invoices: {count, total, paid, outstanding}`, `outstanding_balance` (sum of unpaid invoice totals), `open_actions` (actions not done), `first_activity` and `last_activity` (earliest and latest document timestamps, ISO or null).
  - `documents`: `quotes[] {id, number: null, date, status, total}`, `sales_orders[] {id, number, date, status, total}`, `delivery_notes[] {id, number, date, status}`, `invoices[] {id, number, date, status, total, paid_at}`. The quote `number` is always null. [code]
  - `actions[]`: customer action payloads.
- Delivery notes are matched through their sales order's customer or their quote's customer. Totals are `money()` strings.
- 404: unknown customer.

**GET /api/customers/<id>/actions/**: `CustomerActionListCreateView.get` (`api_customer_views.py:44`)

- 200: `{"results": [action payloads]}`. Not paginated. 404: unknown customer.

**POST /api/customers/<id>/actions/**: `CustomerActionListCreateView.post` (`api_customer_views.py:48`)

- Body: `title` (required), `note`, `due_date` (`YYYY-MM-DD`), `done`.
- 201: action payload. 400: `{"title": ["This field is required."]}`, including for a whitespace-only title. [verified] 404: unknown customer.

**PATCH /api/customers/<id>/actions/<aid>/**: `CustomerActionDetailView.patch` (`api_customer_views.py:54`)

- Merges `title`, `note`, `due_date` and `done` from the body over the current values. 200, 400 or 404. 404 is also returned when the action belongs to another customer.

**DELETE /api/customers/<id>/actions/<aid>/**: `CustomerActionDetailView.delete` (`api_customer_views.py:58`)

- 204. 404 when the action does not belong to that customer.

### 3.4 Companies

**GET /api/companies/**: `CompanyListCreateView.get` (`backend/views/api_company_views.py:12`)

- Query: `q` (icontains over `name`, `email`, `tax_code`, `commercial_registration`, `city`, `country`, `phone`), `status_filter` (`active` or `inactive`; other values are ignored), `page`. Ordering: `-is_active`, then `name`.
- 200: envelope with `page_size: 9` and company payloads.

**POST /api/companies/**: `CompanyListCreateView.post` (`api_company_views.py:19`)

- JSON or multipart (`logo` file). `company_form` is bound to `request.data` and `request.FILES`.
- `email` must be unique among companies. The check lives in `company_forms.clean_email`; the model field is not unique. Message: `"A company with this email address already exists."`
- `is_active` is a checkbox, so it is `False` when absent. [code]
- 201: company payload. 400: field errors.

**GET /api/companies/<id>/stats/**: `CompanyStatsView.get` (`api_company_views.py:25`)

- 200: `{"quotes": {"count", "total"}, "sales_orders": {"count", "total"}, "invoices": {"count", "total", "paid"}, "created_at"}`. `total` is the sum of item `total_price` values, returned as a float. 404: unknown company.

**GET /api/companies/<id>/**: `CompanyDetailView.get` (`api_company_views.py:30`). 200 company payload, or 404.

**PUT /api/companies/<id>/**: `CompanyDetailView.put` (`api_company_views.py:33`). PATCH uses the same handler.

- Same validation and multipart support as create, bound to the existing instance. PATCH is not partial.
- An omitted `is_active` preserves the current company status. New companies default to active.
- 200, 400 or 404.

**DELETE /api/companies/<id>/**: `CompanyDetailView.delete` (`api_company_views.py:39`)

- The company service counts linked quotes, sales orders and invoices.
- Without `force`, if any count is above zero: 409 `{"detail": "Cannot delete company \"<name>\" because it has linked documents.", "code": "restricted", "stats": {"quotes", "sales_orders", "invoices"}}`. [verified]
- With `?force=1` or `?force=true`: sets `company_profile` to null on linked quotes, sales orders and invoices, then deletes the company. 204. [verified: the quote's `company_profile_id` became null]
- 404: unknown company.

### 3.5 Products and product import

**GET /api/products/**: `ProductListCreateView.get` (`backend/views/api_product_views.py:13`)

- Query: `search` (icontains on `name`, `manfacturer` or `model_number`), `page`. Ordering: `name`.
- 200: envelope with `page_size: 10`, `search` echoed, and product payloads.

**POST /api/products/**: `ProductListCreateView.post` (`api_product_views.py:19`)

- Body: `product_form` fields `name`, `description`, `product_type`, `manfacturer`, `model_number`, `cost_price`, `selling_price`.
- `product_forms.clean` adds rules: `cost_price` is required and must be greater than 0; `selling_price` is required and must be greater than 0; `selling_price` must be at least `cost_price`. These errors are non-field errors under `__all__`.
- 201: product payload. 400: field errors.

**GET /api/products/<id>/**: `ProductDetailView.get` (`api_product_views.py:25`). 200 or 404.

**PUT /api/products/<id>/**: `ProductDetailView.put` (`:75`). PATCH uses the same handler.

- Full validation on every call. A partial body such as `{"name": "X"}` returns `{"cost_price": ["This field is required."], "selling_price": ["This field is required."], "__all__": ["Cost price is required and must be greater than 0."]}`. [verified]
- 200, 400 or 404.

**DELETE /api/products/<id>/**: `ProductDetailView.delete` (`api_product_views.py:34`)

- 400: `{"detail": "Cannot delete product \"<name>\" because it is used on one or more quotes."}` when any `QuoteItem` references the product.
- A reference from a sales order, delivery note or invoice item also returns 400. An unreferenced product is deleted.
- 404: unknown product.

**POST /api/products/bulk-delete/**: `ProductBulkDeleteView.post` (`api_product_views.py:40`)

- Body: `ids` (or the undocumented alias `selected_products`). Values are coerced with `int()`.
- The body accepts `ids` or the legacy alias `selected_products`. Values must be a list of integer IDs. Invalid or empty lists return 400.
- Each ID is counted once. References from any of the four document line tables block deletion.
- 200: `{"deleted": <deleted count>, "blocked": <referenced count>, "not_found": <missing count>}`.
- Gotchas:
  - A string `ids` value is iterated character by character, so `"12"` becomes `[1, 2]`. [verified indirectly: the traceback named product id 1]

**POST /api/products/import/extract/**: `ProductImportExtractView.post` (`api_product_import_views.py:142`)

- Auth: session. The user must have saved AI settings (`_user_ai_ready`, `:113`), which must pass `validate_ai_base_url`, have a model id and have a decryptable key.
- Body: `multipart/form-data`. Files are read from `files`, then `file`, then any uploaded field. Limits: 1 to 10 files (`MAX_FILES`), total at most 25 MB (`MAX_TOTAL_BYTES`), checked against the reported size and again after reading.
- Accepted types: PDF, PNG, JPEG and WebP. The type comes from the client's content type or the file extension, not from the file contents. [code]
- PDFs are rendered page by page to PNG at 2x scale with PyMuPDF (`_pdf_to_png_pages`, `:62-74`). Every page is sent to the provider. There is no page cap. [code]
- Calls `extract_products_from_images(images=..., base_url=..., model_id=..., api_key=...)` from `backend/vlm_extract.py`. That module was not reviewed here.
- 200: `{"products": [{"name", "description", "product_type", "manfacturer", "model_number", "detected_price", "source", "duplicate": {"id", "name"} or null}]}`. Rows with an empty name are dropped. `duplicate` matches an existing product with the same manufacturer and model number (case-insensitive), or the same manufacturer and name.
- No database writes.
- 400 `detail` messages:
  - Configuration: `"Configure AI settings before importing."`, the URL errors, `"model_id is required in AI settings."`, `"API key is required in AI settings."`
  - Files: `"At least one file is required."`, `"At most 10 files allowed."`, `"Only PDF, PNG, JPEG, and WebP files are allowed."`, `"Total upload size exceeds 25 MB."`, `"Could not read PDF file."`, `"No processable pages/images found."`
- 502 `detail` messages, chosen by substring match on the exception text:
  - `"AI provider rejected the API key or request."` when the text contains `401`, `403`, `auth`, `api key` or `unauthorized`
  - `"AI provider unreachable. Check base_url and try again."` when it contains `timeout`, `timed out` or `connection`
  - `"AI extraction failed. Check model_id and provider support for vision + structured output."` otherwise

**POST /api/products/import/commit/**: `ProductImportCommitView.post` (`api_product_import_views.py:207`)

- Body: `{"products": [row, ...]}`. A missing, non-list or empty `products` returns 400 `{"detail": "products must be a non-empty list."}`. [verified] Each row is validated with `product_form(data=row)`.
- All-or-nothing validation: if any row fails, 400 `{"errors": [{"index": i, "fields": {...}}]}` and nothing is saved. A non-object row reports `non_field_errors: ["Invalid product row."]`.
- If all rows are valid, they are saved inside `transaction.atomic()`. 200: `{"created": n}`.
- No duplicate check happens here. The extract response is the only duplicate check.
- A JSON array body raises `AttributeError` and returns 500. [verified]

### 3.6 Dashboard

**GET /api/dashboard/**: `DashboardView.get` (`backend/views/api_dashboard_views.py:10`)

- No parameters. 200: dashboard payload (3.0).
- `total_revenue` is the sum of every `QuoteItem.total_price`, regardless of quote status. [code]
- `revenue_chart` covers the last six calendar months (labels `%b`), summing item totals by quote `created_at`. [code]
- `sales_chart` gives the top four manufacturers by item total, with `"Other"` for blank names. When there are no sales it returns `{"labels": ["No sales yet"], "values": [0]}`. [code]

### 3.7 Quotes

**GET /api/quotes/**: `QuoteListCreateView.get` (`backend/views/api_quote_views.py:16`)

- Query: `customer` (icontains on the customer name), `date_from` and `date_to` (`YYYY-MM-DD` against `quote_date`; malformed values ignored), `page`. Ordering: `-created_at`. There is no status filter.
- 200: envelope with `page_size: 10`, echoing `customer`, `date_from` and `date_to`. Results are quote list rows.

**POST /api/quotes/**: `QuoteListCreateView.post` (`api_quote_views.py:25`)

- Body:
  - `customer` (or alias `customer_profile`): required customer id.
  - `company_profile`: optional id of an active company.
  - `tax_profile`: optional id of an active tax profile. When present it sets `tax_profile` and snapshots `tax_rate` from the profile. When absent, `tax_rate` is `0.00` and `tax_profile` is null.
  - `items`: list of `{product, unit_price, quantity, cost_price?}`. Quantity must be a positive integer. Prices must be non-negative. `cost_price` defaults to the product's cost price, or 0. A row with product, price and quantity all empty is skipped.
- 201: quote detail (3.0). Unit and cost prices are finite and rounded to two decimal places. Each item total is rounded unit price times quantity.
- 400 keys: `customer`, `company_profile`, `tax_profile`, `items`. Whole-field messages include `"Please select a customer."` (missing), `"Selected customer not found."`, `"Selected company not found or inactive."`, `"Selected tax profile not found or inactive."`, and `"Items must be a list."` (`items` is not a list, [verified]). The item messages are:
  - `"Item N: Please select a product."`, `"Item N: Please enter a unit price."`, `"Item N: Please enter a quantity."`
  - `"Item N: product or prices are invalid."` (unknown product, or a value that cannot be parsed)
  - `"Item N: Quantity must be greater than zero."`, `"Item N: Unit price cannot be negative."`, `"Item N: Cost price cannot be negative."`
  - `"Item N: invalid payload."` (row is not an object)
  - `"Please add at least one complete item to the quote."`
- The quote and all its items are created atomically. `quote_date` defaults to now and `status` is `active`. Unexpected faults return 500.
- Known failures:
  - `quantity: 1.9` (JSON number) is truncated to 1 by `int()`. [verified]
  - `quantity: "1.9"` (string) is rejected with the "product or prices are invalid" message. [verified]

**GET /api/quotes/<id>/**: `QuoteDetailView.get` (`api_quote_views.py:31`). 200 quote detail or 404.

**PUT /api/quotes/<id>/**: `QuoteDetailView.put` (`api_quote_views.py:38`). PATCH uses the same handler.

- PATCH is identical to PUT. The body must include `customer` and at least one item. A partial body such as `{"tax_profile": 2}` returns `{"customer": ["Please select a customer."]}`. [verified]
- Overwrites `customer_profile`, `company_profile`, `tax_profile` and `tax_rate`. An omitted company or tax clears it. Then deletes all items and recreates them, inside one transaction.
- A sales order, delivery note or invoice linked to the quote blocks editing until the linked documents are reverted.
- 200: quote detail. 400: validation errors or a converted-quote lock. 404: unknown quote.

**DELETE /api/quotes/<id>/**: `QuoteDetailView.delete` (`api_quote_views.py:34`)

- 400 `"Cannot delete a quote that has been converted to a sales order."` when a sales order exists.
- 400 `"Cannot delete a quote that has been converted to a delivery note or invoice."` when any delivery note or invoice references it.
- Otherwise deletes the quote (items cascade). 204. 404: unknown quote.

**GET /api/quotes/form-options/**: `QuoteFormOptionsView.get` (`api_quote_views.py:45`)

- 200: `{"customers": [customer briefs, all, ordered by name], "companies": [{"id", "name", "city"}] (active only), "tax_profiles": [{"id", "name", "rate", "percentage"}] (active only), "manufacturers": [distinct non-blank strings]}`. Not paginated.

**GET /api/quotes/selectors/customers/**: `QuoteCustomerSelectorView.get` (`api_quote_views.py:50`)

- Query: `search` (icontains on name or phone). Returns at most 50 customers ordered by name: `{"results": [customer briefs]}`.

**GET /api/quotes/selectors/products/**: `QuoteProductSelectorView.get` (`api_quote_views.py:57`)

- Query: `search` (icontains on name or model number), `manufacturer` (exact match). Returns at most 50 products ordered by name: `{"results": [quote-variant product briefs]}`, which include `cost_price`.

### 3.8 Sales orders and quote workflow actions

**GET /api/sales-orders/**: `SalesOrderListView.get` (`backend/views/api_sales_order_views.py:13`)

- Query: `customer`, `status` (`confirmed` or `fulfilled`; any other value returns an empty list), `date_from` and `date_to` (against `created_at`), `page`. Ordering: `-created_at`.
- 200: envelope with `page_size: 10`, echoing the filters. Results are sales order list rows.
- POST returns 405. Sales orders are created through quote conversion.

**GET /api/sales-orders/<id>/**: `SalesOrderDetailView.get` (`api_sales_order_views.py:23`). 200 sales order detail or 404.

- PUT, PATCH and DELETE return 405. The code comment calls this a "price lock". [verified by test]

**POST /api/sales-orders/<id>/fulfill/**: `SalesOrderFulfillView.post` (`api_sales_order_views.py:28`)

- Conditional update from `confirmed` to `fulfilled`. 200: sales order detail.
- 400 when already fulfilled. 404 for an unknown order.

**POST /api/sales-orders/<id>/unfulfill/**: `SalesOrderUnfulfillView.post` (`api_sales_order_views.py:34`)

- Conditional update from `fulfilled` to `confirmed`. 200: sales order detail.
- 400 when already confirmed. 404 for an unknown order.

**POST /api/quotes/<id>/accept/**: `QuoteAcceptView.post` (`api_sales_order_views.py:40`)

- Sets `status` to `accepted` when it is not already (saves only that field). Idempotent. 200: quote detail. 404: unknown quote.
- Acceptance does not gate conversion. The "free chain" lets any quote be converted (test `test_convert_without_accept_succeeds_free_chain`).

**POST /api/quotes/<id>/unaccept/**: `QuoteUnacceptView.post` (`api_sales_order_views.py:45`)

- Sets `status` to `active`. Idempotent. 200: quote detail. 404: unknown quote.

**POST /api/quotes/<id>/convert-to-sales-order/**: `QuoteConvertToSalesOrderView.post` (`api_sales_order_views.py:50`)

- No body. No status requirement.
- If the quote already has a sales order: 400 `{"detail": "Quote already converted to a sales order.", "sales_order": <id>}`.
- Otherwise, in one `transaction.atomic()`:
  - creates a `SalesOrder` with `order_number` `SO-YYYY-NNNN` from `DocumentCounter.next_number("SO")`;
  - copies company, customer and tax profile, and snapshots `tax_rate`;
  - bulk-creates `SalesOrderItem` rows copying product, unit price, cost price, quantity and total.
- 201: sales order detail. 404: unknown quote.
- If the sales-order insert loses a uniqueness race, the transaction rolls back and the service returns the existing order ID in the duplicate response.

**POST /api/sales-orders/<id>/revert-to-quote/**: `SalesOrderRevertToQuoteView.post` (`api_sales_order_views.py:56`)

- No body. No status guard. In one transaction: deletes the order's invoice (if any); for each delivery note, deletes its invoices and then the note; then deletes the order, whose items cascade.
- 200: quote detail for the original quote, which is kept. 404: unknown order.
- Irreversible. Downstream documents are gone. The quote can be converted again. [verified by test]

### 3.9 Delivery notes

**GET /api/delivery-notes/**: `DeliveryNoteListView.get` (`backend/views/api_delivery_note_views.py:13`)

- Query: `customer` (icontains, matched against the customer of the linked sales order or quote), `status` (`pending` or `delivered`), `date_from` and `date_to` (against `created_at`), `page`. Ordering: `-created_at`.
- 200: envelope with `page_size: 10`, echoing the filters.

**GET /api/delivery-notes/<id>/**: `DeliveryNoteDetailView.get` (`api_delivery_note_views.py:25`). 200 delivery note detail or 404.

**POST /api/sales-orders/<id>/create-delivery-note/**: `SalesOrderCreateDeliveryNoteView.post` (`api_delivery_note_views.py:30`)

- No body. Creates a delivery note (`DN-YYYY-NNNN`, status `pending`) linked to the order. Copies every sales order item's product and quantity, without prices.
- 201: delivery note detail. 404: unknown order.
- No limit on the number of delivery notes per order, and no tracking of delivered quantity. Each note carries the full item list. `test_multiple_notes_per_so` asserts this. [verified by test]

**POST /api/quotes/<id>/convert-to-delivery-note/**: `QuoteConvertToDeliveryNoteView.post` (`api_delivery_note_views.py:48`)

- Same as above, but linked to the quote and not to a sales order. No duplicate check. 201 or 404.

**POST /api/delivery-notes/<id>/deliver/**: `DeliveryNoteDeliverView.post` (`api_delivery_note_views.py:36`)

- Body: optional `received_by`. A missing or null value becomes `""`. A non-string returns 400 `"received_by must be a string."`. A value longer than 100 characters after stripping returns 400 `"received_by must be at most 100 characters."`.
- Conditional update from `pending` to `delivered`, setting `delivery_date` to now and `received_by`. 200: delivery note detail.
- 400 when already delivered. 404 for an unknown delivery note.

**POST /api/delivery-notes/<id>/undeliver/**: `DeliveryNoteUndeliverView.post` (`api_delivery_note_views.py:43`)

- Conditional update from `delivered` to `pending`, clearing `delivery_date` and `received_by`. 200: delivery note detail.
- 400 when already pending. 404 for an unknown delivery note.

**POST /api/delivery-notes/<id>/revert/**: `DeliveryNoteRevertView.post` (`api_delivery_note_views.py:54`)

- No body. No status guard. Deletes the note's invoices, then the note, in one transaction. 204. 404: unknown note.

### 3.10 Invoices

**GET /api/invoices/**: `InvoiceListView.get` (`backend/views/api_invoice_views.py:13`)

- Query: `customer` (icontains on the customer name), `status` (`unpaid` or `paid`), `date_from` and `date_to` (against `created_at`), `page`. Ordering: `-created_at`.
- 200: envelope with `page_size: 10`, echoing the filters.

**GET /api/invoices/<id>/**: `InvoiceDetailView.get` (`api_invoice_views.py:23`). 200 invoice detail or 404.

**POST /api/sales-orders/<id>/create-invoice/**: `SalesOrderCreateInvoiceView.post` (`api_invoice_views.py:28`)

- Optional body: `delivery_note` (id). When present it must be a delivery note whose `sales_order_id` is this order. Otherwise 400 `"Delivery note does not belong to this sales order."`, which is also returned for unknown or non-integer ids.
- If an invoice already references the order or its source quote, the endpoint returns 400 `{"detail": "Source document already has an invoice.", "invoice": <existing id>}`.
- Otherwise creates the invoice (`INV-YYYY-NNNN`) in one transaction. Copies company, customer, tax profile and `tax_rate` from the order, and copies the items including cost price.
- 201: invoice detail. 404: unknown order.

**POST /api/delivery-notes/<id>/create-invoice/**: `DeliveryNoteCreateInvoiceView.post` (`api_invoice_views.py:37`)

- If the delivery note has a sales order, creates the invoice through the order path. The duplicate check uses `sales_order_id`, and `delivery_note` is set.
- Else, if it has a quote, the invoice is built from the quote. The duplicate check uses `quote_id` only.
- Else 400 `"Delivery note has no source document."`.
- Duplicate: 400 with the same shape as above. 201: invoice detail. 404: unknown delivery note.

**POST /api/quotes/<id>/convert-to-invoice/**: `QuoteConvertToInvoiceView.post` (`api_invoice_views.py:43`)

- Creates an invoice straight from the quote (`sales_order` null), with the duplicate check on `quote_id`.
- An invoice created from a sales order does not set `quote`, so the check cannot see it. A quote invoiced through its sales order can therefore also be invoiced directly, producing two invoices. [verified: 201 on the second request, and two invoices counted]
- 201 invoice detail, 404 unknown quote, or 400 with the existing invoice ID if the quote was already invoiced directly or through its sales order.

**POST /api/invoices/<id>/revert/**: `InvoiceRevertView.post` (`api_invoice_views.py:49`)

- Deletes the invoice (items cascade). No paid-status guard. 204. 404: unknown invoice.

**POST /api/invoices/<id>/mark-paid/**: `InvoiceMarkPaidView.post` (`api_invoice_views.py:55`)

- Body: `payment_method` (max 50 characters) and `payment_reference` (max 100). Absent keeps the current value. `null` is stored as `""`. A non-string returns 400 `"<name> must be a string."`. Too long returns 400 `"<name> must be at most <n> characters."`.
- Conditional update from `unpaid` to `paid`, setting `paid_at` to now. 200: invoice detail.
- 400 `{"detail": "Invoice is already paid."}`. 404 for unknown ids, because the invoice is fetched first.

**POST /api/invoices/<id>/mark-unpaid/**: `InvoiceMarkUnpaidView.post` (`api_invoice_views.py:68`)

- Conditional update from `paid` to `unpaid`. Clears `paid_at`, `payment_method` and `payment_reference`. 200: invoice detail.
- 400 when already unpaid. 404 for an unknown invoice.

### 3.11 AI settings

**GET /api/ai-settings/**: `AISettingsView.get` (`backend/views/api_ai_settings_views.py:65`)

- 200: `{"base_url", "model_id", "has_api_key", "api_key_hint"}`. With no saved row, the strings are empty and `has_api_key` is `false`.
- `api_key_hint` is `"...<last 4 characters>"`, or `"****"` for keys of four characters or fewer, or `""` when there is no key (`backend/ai_crypto.py:37-42`). The key itself is never returned.
- If the stored token cannot be decrypted, `has_api_key` is `false` and the hint is `""`. [verified]
- If the key cannot be decrypted because `AI_ENCRYPTION_KEY` is empty and DEBUG is off, `decrypt_secret` raises `ImproperlyConfigured` and the request returns 500. [verified]

**PUT /api/ai-settings/**: `AISettingsView.put` (`api_ai_settings_views.py:69`)

- Body:
  - `base_url`: validated by `validate_ai_base_url`.
  - `model_id`: required.
  - `api_key`: optional on update, required on the first save. A whitespace-only value is rejected. Omitted or empty keeps the stored key. When a key is already stored, the message is `api_key cannot be blank whitespace.`. When none is stored, the next check overwrites it with `api_key is required.` [verified]
- Upserts the `UserAISettings` row for `request.user`. The key is encrypted with Fernet (`ai_crypto.encrypt_secret`). The encryption step raises `ImproperlyConfigured` in the same case as GET. [verified: PUT with DEBUG off and an empty key returns 500]
- 200: settings payload. 400: `{"base_url": [...], "model_id": [...], "api_key": [...]}` as applicable.
- `validate_ai_base_url` (`api_ai_settings_views.py:34-61`):
  - the value must be non-empty, parse as a URL, and use `http` or `https` (`http` only when DEBUG is on);
  - it must include a host and must not contain credentials;
  - unless `AI_ALLOW_PRIVATE_BASE_URLS` is set, every address the host resolves to (via `socket.getaddrinfo`) must be global (`is_global`).
  - A non-numeric port, for example `http://127.0.0.1:abc/v1`, makes `parsed.port` raise `ValueError` while the host is resolved (default settings only). The `except OSError` does not catch it, so the PUT returns 500. [verified]

### 3.12 Print presets

Section 5 explains the data model and the template rules. These are the endpoints.

**GET /api/print-presets/?document_type=<type>**: `PrintTemplateView.get` (`api_print_preset_views.py:20`)

- Requires `document_type`. 400 `"document_type query parameter is required."` when missing. 400 `"document_type must be one of: quote, sales_order, delivery_note, invoice."` when invalid.
- 200: print template payload. The user's saved row is returned with `is_factory: false`. With no saved row, the factory default is returned with `is_factory: true` and `id: null`.

**PUT /api/print-presets/**: `PrintTemplateView.put` (`api_print_preset_views.py:24`)

- Body: `{"document_type": "<type>", "config": {...}}`. The type is read from the body, not the query string.
- Body not an object: 400 `"Request body must be a JSON object."`. Missing `config`: 400 `"config is required."`. Invalid type: 400 with the list above.
- Validation: `validate_or_raise` (`backend/print_presets/validation.py:272`). When it fails: 400 `{"detail": "Invalid print template configuration.", "errors": [...]}` with every error in one response.
- Success: `update_or_create` on `(owner, document_type)` inside `transaction.atomic()`. Stores the normalized config (`custom_blocks[].order` defaults to 0) and `config_version = config["version"]`. 200: print template payload.
- A `UniqueConstraint` on `(owner, document_type)` (`backend/models.py`, `PrintPreset.Meta`) enforces one row per user and type. [code]

**DELETE /api/print-presets/?document_type=<type>**: `PrintTemplateView.delete` (`api_print_preset_views.py:31`)

- Requires `document_type` in the query string. Deletes the user's row for that type if one exists. 204 whether or not a row existed. A later GET returns the factory default.

**GET /api/print-presets/factory-default/?document_type=<type>**: `PrintPresetFactoryDefaultView.get` (`api_print_preset_views.py:37`)

- Requires `document_type`. 200 with the bare factory config, with no envelope. Keys are `version`, `document_type`, `title`, `number_label`, `sections`, `fields`, `item_columns` and `custom_blocks`. Each call returns a fresh deep copy. [verified by test]

---

## 4. Shared adapters and helpers

`backend/services/_common.py` provides pagination, record lookup, body validation, date and number parsing, and form error formatting. Per-domain services return models, a `Page`, or structured results. The API converts them to dictionaries in `backend/payloads/`. `payloads/common.py` owns page envelopes and shared customer, company, tax, product and sales-order (`sales_order_ref`) briefs. Adapters read request bodies and required query parameters through `backend/views/_request.py` (`request_object`, `required_query_param`) and import only public service modules.

Quote product briefs include cost and selling prices. Sales order, delivery note and invoice item payloads use the shorter document product brief.

`backend/api_errors.py` maps service errors to the response formats in section 1.5. Auth uses `SessionCSRF` and `ensure_csrf_cookie` in `api_auth_views.py`. OCR settings and product import retain their own validation and response helpers.

---

## 5. Print presets

### 5.1 What they are

A print preset is a user's customized version of the layout configuration for one of four printable documents: `quote`, `sales_order`, `delivery_note` and `invoice`. A configuration describes titles, which sections and fields are visible, labels, item-table columns and custom text blocks.

- There is exactly one template per user and document type. It is either a saved customization or the built-in factory default. Users cannot create or duplicate templates. `DELETE` removes the user's saved row, so the factory default applies again. [code: `backend/services/print_templates.py`]
- Factory defaults are Python dictionaries in `backend/print_presets/defaults.py`. They are versioned in code, not stored in the database. `CONFIG_VERSION` is `1`.
- Saved customizations are rows in `PrintPreset` (`backend/models.py`), keyed by `(owner, document_type)` with a unique constraint. They store the JSON config, `config_version`, and timestamps.
- Only the API uses the package. The package holds no rendering code. [code: `grep` finds no other backend consumer]

### 5.2 Structure

Schema constants (`backend/print_presets/schema.py`):

- `DOCUMENT_TYPES`: `quote`, `sales_order`, `delivery_note`, `invoice`.
- `SECTION_IDS` (eight): `header`, `customer`, `items`, `totals`, `payment_status`, `terms`, `signature`, `footer`. `signature` is renderer-owned and is used by delivery notes.
- `FIELD_IDS` (sixteen): `company.name`, `company.email`, `company.phone`, `company.website`, `company.logo`, `company.tax_code`, `company.commercial_registration`, `customer.name`, `customer.phone`, `doc.title`, `doc.number`, `doc.date`, `doc.reference`, `totals.subtotal`, `totals.tax`, `totals.total`.
- `ITEM_COLUMN_IDS` (six built-in): `index`, `name`, `description`, `quantity`, `unit_price`, `total_price`.
- `CUSTOM_BLOCK_PLACEMENTS` (six): `header_after`, `customer_after`, `items_after`, `totals_after`, `terms_before`, `terms_after`.
- Limits: label 80 characters, custom block title 120, custom block content 2000, at most 8 custom blocks.
- `TOP_LEVEL_KEYS`: `version`, `document_type`, `title`, `number_label`, `sections`, `fields`, `item_columns`, `custom_blocks`.

Example (abbreviated, illustrative):

```json
{
  "version": 1,
  "document_type": "quote",
  "title": "QUOTE",
  "number_label": "Quote #",
  "sections": [
    {"id": "header", "visible": true},
    {"id": "customer", "visible": true, "label": "Quote To:"},
    {"id": "items", "visible": true}
  ],
  "fields": {
    "customer.name": {"visible": true, "label": "Customer:"},
    "company.name": {"visible": true, "label": null}
  },
  "item_columns": [
    {"id": "index", "visible": true, "label": "#"},
    {"id": "name", "visible": true, "label": "Item Name"}
  ],
  "custom_blocks": [
    {"id": "notice", "placement": "terms_after", "title": "Notice", "content": "Prices exclude delivery.", "order": 0}
  ]
}
```

### 5.3 Validation rules (`validate_config`, `backend/print_presets/validation.py:71`)

- **Strict keys.** Unknown keys are rejected at the top level, in each section, each field, each item column and each custom block. All eight top-level keys are required.
- **Version.** `version` must be the integer `1`. Booleans are rejected because the check uses `type(...) is int`.
- **Document type.** On PUT, `config.document_type` must equal the body's top-level `document_type`, which is the requested type.
- **Text.** `title` and `number_label` are required strings, at most 80 characters, with the markup check. Section labels, field labels (which may be null), item column labels and custom block titles and content are checked the same way.
- **Sections.** A list. Each item needs `id` (one of `SECTION_IDS`, not duplicated) and a boolean `visible`. `label` is optional. A partial list is accepted. The validator does not require every section.
- **Fields.** An object keyed by `FIELD_IDS`. Each entry needs a boolean `visible` and a `label` (a string or null). Unknown field ids are rejected. A partial object is accepted.
- **Item columns.** A list. The `id` must be a non-empty string, unique, and free of markup. Custom ids are allowed, so columns are free-form. Each needs a boolean `visible` and a string `label`. [verified by test]
- **Custom blocks.** At most 8. Each needs `id` (a string with no length limit), `placement` (one of the six), `title` and `content`. `order` is an optional integer, defaulted to 0 on save by `normalize_config`. Ids are not checked for uniqueness.
- **Markup check** (`validation.py:31-43`). Text is rejected if it matches any of: `<` or `>`, `javascript:`, `on<word>=`, `<script`, `<style`, `url(`, or `</`. The check is deliberately conservative and runs server-side. The renderer escapes output separately (`validation.py:28-30`). The check has false positives: `"Net 30 > 14 days"` and `"Phone=555-1234"` are both rejected. [verified]
- Errors are collected in one list and returned together. Validation does not modify the input.

### 5.4 Factory defaults (`backend/print_presets/defaults.py`)

| Type | Title | Number label | Customer label | Totals | Payment status | Terms | Signature | Reference field | Prices in items |
|---|---|---|---|---|---|---|---|---|---|
| quote | QUOTE | Quote # | Quote To: | on | off | on | off | off | on |
| sales_order | SALES ORDER | Order | Sold To: | on | off | on | off | on | on |
| delivery_note | DELIVERY NOTE | Delivery | Deliver To: | off | off | off | on | on | off |
| invoice | INVOICE | Invoice | Bill To: | on | on | on | off | on | on |

Notes:

- The number label values are `"Quote #"`, `"Order "`, `"Delivery "` and `"Invoice "`, with trailing spaces on the last three.
- Field labels are `"Tax Registration:"`, `"Commercial Registration:"`, `"Customer:"`, `"Phone:"`, `"Release date:"`, `"Subtotal:"`, `"Tax:"` and `"Total:"`. The others are null.
- Item column labels are `"#"`, `"Item Name"`, `"Description"`, `"Qty"`, `"Unit Price"` and `"Total"`.
- Factory defaults list all sections in `SECTION_IDS` order, all fields, and all six item columns, with `custom_blocks: []`.
- Terms text is not stored. The comment at `defaults.py:94-97` says the frontend converters supply it.

### 5.5 How a template is selected

1. The frontend calls `GET /api/print-presets/?document_type=<type>` (`frontend/src/api/printTemplates.ts`; `frontend/src/features/print/hooks/usePrintConfig.ts`).
2. The server looks up the user's row for `(request.user, type)`. If it exists it is returned. If not, the factory default for the type is returned. [code: `get_print_template`, `backend/services/print_templates.py`]
3. The client uses `response.data.config`.

Save: `PUT /api/print-presets/` upserts the row. Reset: `DELETE /api/print-presets/?document_type=<type>` removes it. Factory: `GET /api/print-presets/factory-default/?document_type=<type>` returns the built-in config without touching the user's row.

### 5.6 How a template is rendered

Rendering is not done by the backend. It is done in the browser:

- `frontend/src/features/print/components/` holds `PrintDocument.tsx` and `PrintPortal.tsx`. `frontend/src/features/print/hooks/usePrintConfig.ts` fetches the config. The per-document print components sit under `frontend/src/features/*/components/*PrintDocument.tsx`.
- The backend's job ends at validating, storing and serving the config. The renderer reads the section visibility, field labels, item columns and custom blocks from the config.
- The renderer escapes values, and the backend markup check is an extra layer (`validation.py:28-30`). [code]

### 5.7 Limits and notes

- Saving a configuration identical to the factory default still creates a row. That user then no longer picks up future factory changes for that type. There is no "same as default" check. [code]
- Partial `sections`, `fields` and `item_columns` are accepted. The renderer behaviour for missing entries is in the frontend and was not reviewed.
- Custom block ids are not checked for uniqueness.
- The markup rules reject ordinary text such as `Net 30 > 14 days` and `Phone=555-1234`. The `on\w+=` pattern matches `one=` and `phone=`. [verified]

---

## 6. Tests

### 6.1 How to run

From the repository root, using the project venv (Python 3.12):

```
.venv\Scripts\python.exe manage.py test backend
.venv\Scripts\python.exe manage.py test backend -v 2
.venv\Scripts\python.exe manage.py test backend.tests_print_presets
```

Result on 2026-11-10, after the fix plan: `Ran 211 tests in 39.8s`, `OK (skipped=5)` (206 passed). Before the service layer the suite was 91 tests. One test (`tests_services_architecture`) starts a fresh Python interpreter to check the package import, and two tests that provoke a 5xx on purpose now print an `ERROR django.request` line, because request errors are logged to stderr (D4). The tests use an in-memory SQLite database (`file:memorydb_default?mode=memory`), so `db.sqlite3` is not touched. Django's default discovery finds `tests.py` and `tests_*.py`. There is no `backend/tests/` directory.

The five skipped tests are in `tests_legacy_import.py`. They skip when no legacy QuoteX 0.2 database is found (`legacy_import.legacy_default_db()`). When one is found, they run read-only against it and assert hard-coded counts (4 companies, 347 products).

### 6.2 What is covered

| File | Class | Tests | Covers |
|---|---|---|---|
| `backend/tests.py` | `ApiAuthTests` | 5 | CSRF cookie bootstrap; login without CSRF is 403; wrong password is 400; login then `me`; logout needs CSRF and clears the session |
| `backend/tests.py` | `QuoteMoneyTests` | 4 | Totals with a tax profile; quote create needs items; a quote PUT with an unknown product is atomic; a quote PUT replaces its items |
| `backend/tests.py` | `DeleteProtectionTests` | 2 | Customer with quotes cannot be deleted (400); product used on a quote cannot be deleted (400) |
| `backend/tests.py` | `ProductValidationTests` | 1 | Model-level rejection of zero cost (`full_clean`, not the API) |
| `backend/tests.py` | `CustomerCrudTests` | 8 | PUT; partial PATCH; blank name rejected; sort by name and phone; invalid ordering falls back; search with sort; delete when no quotes |
| `backend/tests_ai_import.py` | `AISettingsApiTests` | 6 | Defaults; key encrypted and masked; blank key keeps the stored key; credentials in URL rejected; private provider URL rejected (with the override off); first save needs a key; anonymous GET is 403 |
| `backend/tests_ai_import.py` | `ProductImportCommitTests` | 2 | All-or-nothing validation with the error index; bulk create |
| `backend/tests_ai_import.py` | `ProductImportExtractTests` | 3 | Unsupported type is 400; extraction with a mocked provider marks duplicates; anonymous is 403 |
| `backend/tests_legacy_import.py` | `LegacyImportServiceTests` | 5 (all skipped here) | The legacy importer service (not HTTP): dry run, refuse and replace modes, idempotence, and that the legacy file is unchanged |
| `backend/tests_print_presets.py` | `PrintTemplateAPITests` | 13 | Factory defaults for each type; GET validation and fallback; PUT, upsert and deep copy; DELETE reset; owner isolation; about 20 invalid-config cases; free-form item columns; custom block order default; factory accessors return copies |
| `backend/tests_sales_docs.py` | `SalesOrderDocBase` subclasses | 42 | Quote accept and convert; double conversion; SO numbering; price lock (405s); fulfill and unfulfill; revert to quote; quote delete guard; SO list filters and detail shape; delivery notes (create, multiple, deliver, filters, anonymous 403); invoices (create paths, tax math, duplicates, DN ownership, mark paid and unpaid, immutability, numbering, list filters); free-chain jumps and reverts |

Breakdown of the 42 sales-docs tests: `SalesOrderConversionTests` 7, `SalesOrderFulfillTests` 2, `SalesOrderRevertTests` 1, `SalesOrderListTests` 2, `SalesOrderPriceLockTests` 2, `ConvertedQuoteDeleteTests` 2, `DeliveryNoteTests` 7, `InvoiceTests` 12, `FreeChainJumpTests` 7.

Tests use `force_authenticate` for most cases. That bypasses both session auth and CSRF. Only `ApiAuthTests` uses `enforce_csrf_checks=True` (and only for login and logout).

### 6.3 Service layer coverage

`backend/tests_api_contract.py` checks endpoint behavior, error bodies and exact payload keys; `tests_api_quote_fixes.py`, `tests_api_document_fixes.py` and `tests_api_catalog_fixes.py` pin the HTTP result of each fix. `backend/tests_services*.py` exercise the 64 public service operations, business rules and fix regressions; `tests_services_not_found.py` checks every id-taking operation against unknown and malformed ids. `tests_services_architecture.py` enforces the import boundaries (services, adapters, payloads), the exact exported names, and that importing `backend.services` loads neither the models nor `tkinter`.

---

## 7. Notes and gotchas

Items marked `[verified]` were reproduced by running the views against the in-memory test database. Items marked `[code]` were read from source only. Probe scripts were kept outside the repository and `db.sqlite3` was not modified.

### 7.1 API behavior and known issues

1. Product deletion checks references from quotes, sales orders, delivery notes and invoices (F2).
2. Bulk deletion deduplicates IDs and counts deleted, blocked and missing products (F3).
3. Business endpoints that consume a request body reject JSON arrays with 400 (F1). Auth and OCR keep their existing request handlers.
4. Quote item prices reject non-finite values and are rounded before saving (F4).
5. Quote item quantities require a positive integer (F5).
6. Unknown API paths (`/api` and `/api/...`) return `404 {"detail": "Not found."}` as JSON instead of the SPA shell (F15, `main/frontend_views.py`).
7. **The DEBUG `/static/` route returns 500.** `[verified]` `main/urls.py:31-32` calls `static(settings.STATIC_URL)` without `document_root`. The `runserver` staticfiles handler masks this during development. The comment at `main/urls.py:27-30` says DEBUG serves static files through the staticfiles finders, which is not what the code does.
8. **AI settings GET and PUT return 500 when `AI_ENCRYPTION_KEY` is empty and DEBUG is off.** `[verified]` `_fernet_key` raises `ImproperlyConfigured` (`backend/ai_crypto.py:19`). `decrypt_secret` only catches `InvalidToken` and `ValueError` (`backend/ai_crypto.py:33`), so the error escapes. A token that does not decrypt, for example after the key is rotated, is silently treated as "no key" (`has_api_key: false`, hint `""`). [verified]
9. Tax create defaults to active. Tax updates preserve omitted status (F9).
10. Tax forms accept multipart requests (F9).
11. Company updates preserve omitted status (F9).
12. Invoice creation checks for an existing invoice both directly on the quote and via its sales order (F7).
13. Unknown status-transition targets return 404 (F8).

### 7.2 Business rules and gaps

14. Customer deletion checks references from quotes, sales orders and invoices (F6).
15. Converted quotes are locked against editing (F12).
16. **Tax delete ignores sales orders and invoices.** `[verified]` `TaxDetailView.delete` (`api_tax_views.py:29`) only checks quotes. Sales orders and invoices use `SET_NULL`, so the tax is detached silently. Their `tax_rate` snapshot survives.
17. **No delivered-quantity tracking.** `[code; asserted by test]` Any number of delivery notes can be created from an order or quote. Each one carries the full item list, so over-delivery is possible.
18. **Acceptance is informational.** `[code]` Accept and unaccept set a status field that nothing reads for gating. Conversions are free-chain.
19. **Revert endpoints are destructive without guards.** `[code]` Sales order revert-to-quote, delivery note revert and invoice revert delete downstream records with no status check and no confirmation. Reverting an order deletes its invoice, including a paid one.
20. Sales-order and sales-order invoice uniqueness collisions map to duplicate responses (F11). SQLite write transactions begin `IMMEDIATE` with a 20 s busy timeout (`main/settings.py`, `DATABASES["default"]["OPTIONS"]`), so the quote-path duplicate-invoice check cannot interleave with another writer (B3).
21. **Dashboard revenue ignores status.** `[code]` `total_revenue` and the charts sum every quote item, including any status.
22. **PATCH is a full update almost everywhere.** `[verified for quotes, products and taxes]` Only customers and customer actions merge partial bodies. Elsewhere PATCH runs full validation, so partial bodies get 400.
23. **Print templates have no "same as default" check.** `[code]` A save identical to the factory default still creates a row, which stops that user from receiving factory changes.

### 7.3 Security

24. **No login throttling or lockout.** `[code]` DRF has no throttle classes (`main/settings.py:94-101`). Wrong credentials return 400 (not 401), and there is no delay or counter.
25. **`remember_me` is a truthiness check.** `[verified]` `api_auth_views.py:42` treats any non-empty value as true, so the string `"false"` gives a 14-day session.
26. **Business data has no per-user ownership.** `[code]` Any authenticated user can read, change and delete every quote, customer, company, product and invoice. Only print presets and AI settings are per-user.
27. **Cost and margin data goes to every authenticated user.** `[code]` Quote items include `cost_price`, `item_cost_total` and `item_profit`. The quote detail adds `total_cost` and `total_profit`. Quote-variant product briefs include cost, and so does the quote product selector. The product list, detail and write responses (`product_payload`, `backend/payloads/products.py`) also return `cost_price`, `profit_margin` and `profit_amount`. Sales order, delivery note and invoice payloads omit cost.
28. **`/media/` needs no authentication.** `[verified: a missing file returns 404 without a session]` `main/urls.py:23-24` serves `MEDIA_ROOT` without any login check. Uploaded company logos are reachable by anyone who can reach the server. Traversal is blocked by Django's static serve.
29. Unexpected quote write errors propagate to Django’s 500 handling (F10).
30. **AI base URL checks happen once, at resolution time.** `[code]` `validate_ai_base_url` resolves the host with `socket.getaddrinfo` when settings are saved and again on every extract. The outbound request is made in `backend/vlm_extract.py`, which was not reviewed. If that code resolves DNS again without pinning the address, DNS rebinding is possible. `getaddrinfo` has no timeout. `AI_ALLOW_PRIVATE_BASE_URLS` disables the public-address check completely. DEBUG allows `http://`. A non-numeric port (for example `http://127.0.0.1:abc/v1`) makes `parsed.port` raise `ValueError` during host resolution (default settings only). The `except OSError` does not catch it, so the PUT returns 500. [verified]
31. **Product extraction sends every PDF page and has no page cap.** `[code]` `_pdf_to_png_pages` renders every page at 2x (`api_product_import_views.py:62-74`), and a comment flags memory use. Every page is sent to the third-party provider.
32. **File types are not checked against contents.** `[code]` `_guess_mime` (`:46-59`) trusts the client content type or the extension. The bytes are not inspected before they are sent to the provider or PyMuPDF.
33. **Provider errors are classified by substring.** `[code]` `api_product_import_views.py:162-178` matches words such as `auth` in the exception text. A message that happens to contain one of those words is reported as an API key problem.
34. **Hard-coded fallback secret.** `[code]` `main/settings.py:57-60` uses a `django-insecure-...` key when `SECRET_KEY` is unset. The DEBUG-only AI-key fallback in `backend/ai_crypto.py:18` is derived from the same value.
35. **Browsable API is on.** `[code]` The DRF default renderers include `BrowsableAPIRenderer`, so any endpoint answers `Accept: text/html` with HTML.

### 7.4 Inconsistencies and stale code

36. The domain route lists are wired through `backend/urls.py`.
37. Page sizes vary by resource. Each paginated envelope includes `page_size` (F14).
38. Bad login is 400, company delete conflict is 409, and missing business records are 404.
39. **Spelling.** `manfacturer` is used throughout. `backend/froms.py` is the name of the forms re-export module.
40. Shared payload and service helpers centralize document product briefs, pagination and form errors.
41. **Two product summaries.** The quote variant exposes cost and selling price. The document variant does not. Callers must pick the right helper.
42. **`index.html` caching.** `main/frontend_views.py:55-65` says `index.html` is "never cached", but only the immutable header is skipped. No `no-cache` header is set.
43. `quote_form` and `quote_item_form` remain available. The quote service validates through `_quote_input.py`.
44. Customer deletion fetches the customer once.
45. Quote list prefetches line items used to calculate totals.
46. **Delivery note payloads assume a source.** `delivery_note_list_payload` and `delivery_note_detail_payload` (`backend/payloads/delivery_notes.py`) read `sales_order` or `quote` as the source without checking. A note with neither would raise `AttributeError`. This cannot happen through the API. [code]
47. Bulk product delete accepts the legacy `selected_products` alias.
48. **Inconsistent document-type input.** Print GET and DELETE read `document_type` from the query string. PUT reads it from the body.
49. Business service form errors deduplicate identical messages (F16). The OCR import has its own formatter.
50. **Overwritten AI key message.** `[verified]` `AISettingsView.put` assigns `errors["api_key"]` twice (`api_ai_settings_views.py:81-84`). When no key is stored, a whitespace-only key shows `"api_key is required."` instead of `"api_key cannot be blank whitespace."`.

### 7.5 TODO-style comments

- `backend/views/api_product_import_views.py:67`: `ponytail: 2x render; drop scale if memory becomes an issue`. Memory risk; see 31.
- `backend/ai_crypto.py:17`: `ponytail: local fallback keeps development setup-free`. Dev-only key derivation; see 34.
- `# Make optional during migration` in `backend/forms/quote_forms.py` refers to an unused form.
