# QuoteX backend plan: a service layer shared by the frontend API and the AI agent

Status: implemented on `codex/service-layer` (28 commits above `c584e50`), followed by the review
fixes in [FIX-PLAN.md](FIX-PLAN.md) (17 commits), 2026-11-10.
Companion document: [SPEC.md](SPEC.md) (the AI Agent module that consumes this layer).
Written from `docs/code/backend-api.md`, `docs/code/backend-data-layer.md` and
`docs/code/architecture.md`. References such as "API 7.1 #3" point at numbered items in those
documents.

---

## 1. Goal

Today each DRF view parses the request, validates, applies business rules, talks to the ORM and
builds the response. Nothing else can reuse an operation without going through HTTP.

After this plan:

- Every business operation is a plain Python function in `backend/services/`.
- The DRF views and the agent's ERP tools are two thin adapters over those functions.
- The known defects in the operations are fixed once, in the service, for both callers.
- The HTTP contract the React app depends on stays the same, except for the listed fixes
  (section 7).

### 1.1 Principles

1. **Move first, fix second.** Phase 2 moves code without changing behaviour. Phase 3 changes
   behaviour, one fix per commit, each with a test.
2. **Change only what the shared layer needs.** Models, migrations, forms, admin, management
   commands, the legacy import, the launcher and the frontend are not restructured.
3. **Leave the OCR feature alone.** `api_product_import_views.py`, `api_ai_settings_views.py`,
   `vlm_extract.py`, `ai_crypto.py` and `UserAISettings` are not edited, moved or depended on.
4. **Small modules.** One service module per domain, one payload module per domain, no function
   over about 40 lines.

---

## 2. Current state (what matters for this plan)

| Fact | Source |
|---|---|
| 74 endpoints in 13 view modules. Every endpoint is an `APIView` with hand-written methods | API 1.1 |
| Validation is split: ModelForms for tax, company, customer, action, product; hand-written parsing for quotes and document transitions | API 1.1 |
| Response dicts are built by about 35 `_xxx_payload` helpers spread over the view modules, with duplicates (`_form_errors` five times, three identical product briefs, `PAGE_SIZE` four times) | API 4, 7.4 #40 |
| Business rules live inside view methods: delete guards, conversions, numbering, status transitions, revert cascades | API 3.x |
| `backend/services/` exists but holds only the legacy import and its Tkinter window. It has no `__init__.py` | Data 2, 12 #27 |
| 91 backend tests, all through HTTP. No test covers companies, taxes, dashboard, customer profile or actions, product list or bulk delete | API 6.2, 6.3 |
| Known defects reachable through the API: several 500s, wrong counts, incomplete guards | API 7.1, 7.2 |

---

## 3. Target architecture

```mermaid
flowchart TB
    FE["React app"] --> V["backend/views/*<br/>thin DRF adapters"]
    AG["agent/tools/erp/*<br/>thin tool adapters"]
    V --> P["backend/payloads/*<br/>model to dict"]
    AG --> P
    V --> S["backend/services/*<br/>use cases: validate, rules, transactions"]
    AG --> S
    S --> F["backend/forms/*"]
    S --> M["backend/models.py"]
    S --> PP["backend/print_presets/*"]
    V -. "ServiceError to HTTP" .-> EH["backend/api_errors.py"]
```

### 3.1 Layer rules

| Layer | May import | Must not |
|---|---|---|
| `backend/services/` | models, forms, print_presets, Django ORM and transactions | Import DRF, `Request`, `Response`, views, payloads or `agent`. Return HTTP status codes |
| `backend/payloads/` | models (read only) | Query beyond what the given object needs, write, raise business errors |
| `backend/views/` | services, payloads, DRF | Contain ORM writes, business rules or validation beyond reading the request |
| `agent/tools/erp/` | `backend.services`, `backend.payloads` | Import models, forms or views |

The public surface for the agent is `backend.services` and `backend.payloads`. It carries a version
number, `backend.services.SERVICE_API_VERSION = 1`, which the agent checks at start. Removing or
renaming a public function, or changing its arguments, raises the number.

### 3.2 File map

New files:

```
backend/
├── api_errors.py              DRF exception handler: ServiceError to the existing response shapes
├── services/
│   ├── __init__.py            SERVICE_API_VERSION; exposes the domain modules lazily (PEP 562
│   │                          __getattr__), never the legacy ones
│   ├── errors.py              ServiceError, ValidationFailed, NotFound, RuleViolation, Conflict
│   ├── _common.py             Page, paginate(), require_mapping(), parse_date(), to_money(),
│   │                          to_positive_int(), form_errors(), get_or_not_found()
│   ├── taxes.py
│   ├── customers.py           Customers, customer actions, customer profile
│   ├── companies.py
│   ├── products.py
│   ├── quotes.py              Use cases
│   ├── _quote_input.py        Parsing and validation of the quote body and its items
│   ├── sales_orders.py
│   ├── delivery_notes.py
│   ├── invoices.py
│   ├── dashboard.py
│   └── print_templates.py
└── payloads/
    ├── __init__.py
    ├── common.py              money(), rate(), page_envelope(), customer, company, tax and product briefs
    ├── taxes.py, customers.py, companies.py, products.py, quotes.py,
    │   sales_orders.py, delivery_notes.py, invoices.py, dashboard.py, print_templates.py
```

Changed files:

| File | Change |
|---|---|
| `backend/views/api_tax_views.py`, `api_customer_views.py`, `api_company_views.py`, `api_product_views.py`, `api_quote_views.py`, `api_sales_order_views.py`, `api_delivery_note_views.py`, `api_invoice_views.py`, `api_dashboard_views.py`, `api_print_preset_views.py` | Reduced to adapters. URL patterns, view class names and routes do not change |
| `backend/views/api_payloads.py` | Becomes a re-export of `backend/payloads/common.py`, then is deleted in phase 4 |
| `main/settings.py` | `REST_FRAMEWORK["EXCEPTION_HANDLER"] = "backend.api_errors.exception_handler"`; SQLite options (section 8) |
| `backend/models.py` | `tax_rate` defaults become `Decimal("0.00")` on Quote, SalesOrder and Invoice (fix F13), with migration `0041` |
| `backend/tests_services.py`, `backend/tests_api_contract.py` | New test modules |

Untouched: `backend/urls.py`, `backend/forms/*`, `backend/froms.py` (the OCR views still import it),
`backend/admin.py`, `backend/management/*`, `backend/services/legacy_import.py`,
`backend/services/legacy_transfer_app.py`, `backend/print_presets/*`, `api_auth_views.py`, the two
OCR view modules, `launcher.py`.

Adding `backend/services/__init__.py` turns the implicit namespace package into a normal package.
Existing imports of `backend.services.legacy_import` and `backend.services.legacy_transfer_app`
keep working. The new `__init__.py` must not import the legacy modules, so `tkinter` is still
loaded only by the transfer window. It does not import the domain modules eagerly either:
`services.quotes` and the other domains are loaded on first attribute access. An eager import would
load `backend.models`, which fails without `django.setup()`, and PyInstaller's
`collect_submodules("backend")` imports packages without it, so the whole `backend.services`
subtree would drop out of the build (FIX-PLAN A4). `tests_services_architecture.py` checks this in a
fresh interpreter.

---

## 4. Foundations

### 4.1 Errors (`backend/services/errors.py`)

| Class | Carries | HTTP mapping (in `api_errors.py`) | Agent mapping |
|---|---|---|---|
| `ServiceError` | `message`, `extra: dict` | base class | error result |
| `ValidationFailed` | `errors: dict[str, list[str]]` | 400 with `errors` as the body, the same shape the forms produce today | error result with field errors |
| `NotFound` | `model_name` | 404 `{"detail": "No <Model> matches the given query."}`, identical to today | error result |
| `RuleViolation` | `message`, `extra` | 400 `{"detail": message, **extra}` | error result |
| `Conflict` (subclass of `RuleViolation`) | `message`, `code`, `extra` | 409 `{"detail", "code", **extra}` (company delete) | error result |

`api_errors.exception_handler` handles `ServiceError` subclasses and passes everything else to
DRF's default handler. Unexpected exceptions still become 500, and are logged.

### 4.2 Common helpers (`backend/services/_common.py`)

| Helper | Purpose |
|---|---|
| `Page` (frozen dataclass) | `items`, `count`, `page`, `num_pages`, `page_size`, `has_next`, `has_previous`, `start_index`, `end_index`. The service-level result of a paginated list |
| `paginate(queryset, page, page_size)` | Wraps Django's `Paginator.get_page`, keeping today's behaviour for bad and out-of-range pages |
| `require_mapping(data)` | Raises `RuleViolation(NOT_A_JSON_OBJECT)` (400 `{"detail": "Request body must be a JSON object."}`) when the body is not an object. This one call removes the array-body 500s (fix F1). Adapters use the public `backend/views/_request.py` (`request_object`) instead of this private helper |
| `get_or_not_found(queryset_or_model, **lookup)` | Returns the row or raises `NotFound`. Any lookup value that is not an `int` (strings, bools, floats, lists, `None`) is `NotFound`, as with HTTP's `<int:>` routes |
| `to_limit(limit)` | Selector limits: `None` or a non-negative `int`, else `ValidationFailed({"limit": [...]})` |
| `form_errors(form)` | The single replacement for the five `_form_errors` copies; removes duplicate messages (fix F16) |
| `to_money(value, field)` | Parses a Decimal, rejects NaN and Infinity, quantises to two places (fixes F4) |
| `to_positive_int(value, field)` | Accepts integers and integer strings only (fix F5) |
| `parse_date(value)` | `YYYY-MM-DD` or `None`. Keeps today's "ignore malformed" behaviour for filters |

Page sizes stay as they are (10, 9 for companies, 8 for customers) as named constants in each
service module.

### 4.3 Payloads (`backend/payloads/`)

The existing `_xxx_payload` and `_xxx_brief` functions move here unchanged and are deduplicated (one
`product_document_brief` replaces the three identical copies; `sales_order_ref` replaces the
sales-order briefs). Functions that adapters call lose the leading underscore; helpers used inside one
payload module keep it.
`payloads.common.page_envelope(page, row_fn, **echo)` builds the list envelope from a `Page`.

Payloads are shared by both adapters so the agent sees the same shapes the frontend does. Phase 0
snapshot tests pin these shapes before anything moves.

### 4.4 Conventions for service functions

- Reads take keyword filters and return a model instance, a `Page`, or a small dataclass.
- Writes take `data` (a mapping in the same shape as today's JSON body) and return the saved
  instance. They own their `transaction.atomic()` block.
- Functions that act on per-user data take `user` as the first argument (print templates only).
- Each domain module defines `__all__`. That list is the contract the agent's coverage test reads.
- No function takes or returns a DRF object.

### 4.5 What a view looks like afterwards

```python
class ProductDetailView(APIView):
    def get(self, request, pk):
        return Response(product_payload(products.get_product(pk)))

    def put(self, request, pk):
        return Response(product_payload(products.update_product(pk, request.data)))

    patch = put

    def delete(self, request, pk):
        products.delete_product(pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
```

The matching agent tool handler is the same three ideas: call the service, build the payload,
return it.

---

## 5. Service catalogue

"Endpoints" are row numbers in the endpoint table of `docs/code/backend-api.md` section 2.
"Agent" says whether an agent tool uses the function (SPEC.md section 8.3); functions marked "UI
only" go on the agent's exclusion list.

### 5.1 `taxes.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_taxes(search="", page=1)` | 4 | yes | Ordering `-is_active, name` |
| `get_tax(tax_id)` | none | UI only | Used internally and by tests |
| `create_tax(data)` | 5 | yes | `tax_form`. See F9 for `is_active` |
| `update_tax(tax_id, data)` | 6, 7 | yes | Full validation, as today |
| `set_tax_active(tax_id, active=None)` | 9 | yes | `None` toggles (the endpoint). The agent passes an explicit value |
| `delete_tax(tax_id)` | 8 | yes | Refuses when quotes use the tax. Sales orders and invoices keep their frozen rate (`SET_NULL`), as designed |

### 5.2 `customers.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_customers(search="", ordering="name", page=1)` | 10 | yes | `SORT_FIELDS` moves here |
| `search_customers(search="", limit=50)` | 40 | UI only | The quote form's selector |
| `get_customer(customer_id)` | none | UI only | |
| `get_customer_profile(customer_id)` | 12 | yes | Returns a `CustomerProfile` dataclass: customer, stats, documents, actions |
| `create_customer(data)` | 11 | yes | `customer_form` |
| `update_customer(customer_id, data, partial=False)` | 17, 18 | yes | `partial=True` is today's PATCH merge |
| `delete_customer(customer_id)` | 19 | yes | Guard covers quotes, sales orders and invoices (F6). The duplicate fetch goes away |
| `list_customer_actions(customer_id)` | 13 | UI only | The agent gets actions through the profile |
| `create_customer_action(customer_id, data)` | 14 | yes | |
| `update_customer_action(customer_id, action_id, data)` | 15 | yes | Partial merge, as today |
| `delete_customer_action(customer_id, action_id)` | 16 | yes | |

### 5.3 `companies.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_companies(search="", status="", page=1)` | 20 | yes | |
| `get_company(company_id)` | 23 | yes | |
| `get_company_stats(company_id)` | 22 | yes | Returns a `CompanyStats` dataclass |
| `create_company(data, files=None)` | 21 | yes | `company_form`. `files` carries the logo for the HTTP path; the agent passes none |
| `update_company(company_id, data, files=None)` | 24, 25 | yes | See F9 for `is_active` |
| `delete_company(company_id, force=False)` | 26 | yes | Raises `Conflict(code="restricted", extra={"stats": ...})` when linked and not forced |

### 5.4 `products.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_products(search="", page=1)` | 29 | yes | |
| `search_products(search="", manufacturer="", limit=50)` | 41 | UI only | Selector |
| `list_manufacturers()` | part of 39 | UI only | |
| `get_product(product_id)` | 32 | yes | |
| `create_product(data)` | 30 | yes | `product_form` |
| `create_products(rows)` | none | yes | New. Validates every row, then saves all in one transaction, or raises `ValidationFailed` with per-row errors. The OCR commit view keeps its own code |
| `update_product(product_id, data)` | 33, 34 | yes | Full validation, as today |
| `delete_product(product_id)` | 35 | UI only | Delegates to the same guard as below (F2) |
| `delete_products(ids)` | 31 | yes | Returns `BulkDeleteResult(deleted, blocked, not_found)` (F3) |

### 5.5 `quotes.py` and `_quote_input.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_quotes(customer="", date_from=None, date_to=None, page=1)` | 37 | yes | Prefetch items to remove the N+1 on totals (API 7.4 #45) |
| `get_quote(quote_id)` | 42 | yes | Uses the detail queryset (`_quote_qs` today) |
| `quote_form_options()` | 39 | UI only | |
| `create_quote(data)` | 38 | yes | `_quote_input.parse(data)` returns a validated `QuoteInput` or raises `ValidationFailed` with today's keys and messages (`customer`, `company_profile`, `tax_profile`, `items`) |
| `update_quote(quote_id, data)` | 43, 44 | yes | Replace-all semantics, as today. See F12 |
| `set_quote_status(quote_id, status)` | 51, 52 | yes | `accepted` or `active`; idempotent |
| `delete_quote(quote_id)` | 45 | yes | Refuses when converted, with today's two messages |

`_quote_input.py` holds what is now `_parse_items`, `_resolve_customer`, `_resolve_company` and
`_resolve_tax`, each as a small function. The catch-all that turns any exception into
`"Could not create quote: <text>"` is removed (F10).

### 5.6 `sales_orders.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_sales_orders(customer="", status="", date_from=None, date_to=None, page=1)` | 46 | yes | |
| `get_sales_order(order_id)` | 47 | yes | |
| `create_sales_order_from_quote(quote_id)` | 53 | yes | Number from `DocumentCounter` inside the transaction. Raises `RuleViolation("Quote already converted to a sales order.", extra={"sales_order": id})`. A unique-constraint race is caught and reported the same way (F11) |
| `set_sales_order_status(order_id, status)` | 48, 49 | yes | `fulfilled` or `confirmed`. Unknown id is `NotFound` (F8) |
| `revert_sales_order(order_id)` | 50 | yes | Deletes the invoice, delivery notes and their invoices, then the order. Returns the quote |

### 5.7 `delivery_notes.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_delivery_notes(customer="", status="", date_from=None, date_to=None, page=1)` | 54 | yes | |
| `get_delivery_note(note_id)` | 55 | yes | |
| `create_delivery_note_from_sales_order(order_id)` | 56 | yes | |
| `create_delivery_note_from_quote(quote_id)` | 57 | yes | |
| `mark_delivered(note_id, received_by="")` | 58 | yes | Keeps the type and length checks on `received_by` |
| `mark_undelivered(note_id)` | 59 | yes | |
| `revert_delivery_note(note_id)` | 60 | yes | |

### 5.8 `invoices.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `list_invoices(customer="", status="", date_from=None, date_to=None, page=1)` | 61 | yes | |
| `get_invoice(invoice_id)` | 62 | yes | |
| `create_invoice_from_sales_order(order_id, delivery_note_id=None)` | 63 | yes | |
| `create_invoice_from_delivery_note(note_id)` | 64 | yes | |
| `create_invoice_from_quote(quote_id)` | 65 | yes | Duplicate check covers both paths (F7) |
| `mark_invoice_paid(invoice_id, payment_method=<keep>, payment_reference=<keep>)` | 67 | yes | Omit an argument to keep the stored value; pass `None` or `""` to clear it (FIX-PLAN B2). The HTTP view passes through only the keys present in the body, so the HTTP contract is unchanged. `SERVICE_API_VERSION` stays 1: no agent had been released |
| `mark_invoice_unpaid(invoice_id)` | 68 | yes | Unknown id is `NotFound` (F8) |
| `revert_invoice(invoice_id)` | 66 | yes | |

The three create functions share one private `_create_invoice(source, ...)`, as the views do today.
A duplicate raises `RuleViolation("Source document already has an invoice.", extra={"invoice": id})`.

### 5.9 `dashboard.py` and `print_templates.py`

| Function | Endpoints | Agent | Notes |
|---|---|---|---|
| `dashboard.get_dashboard()` | 36 | yes | Returns a `Dashboard` dataclass. Same numbers as today |
| `print_templates.get_print_template(user, document_type)` | 71 | yes | Saved row or factory default |
| `print_templates.get_factory_print_template(document_type)` | 74 | yes | |
| `print_templates.save_print_template(user, document_type, config)` | 72 | yes | Uses `print_presets.validate_or_raise`; its `ConfigValidationError` is translated to `ValidationFailed` with the current body shape |
| `print_templates.reset_print_template(user, document_type)` | 73 | yes | |

Total: 64 public functions. 56 are used by agent tools and 8 are UI only.

---

## 6. Phases

Run `manage.py test backend` after every step. The suite must stay at 91 run, 86 passed, 5 skipped,
plus the new tests. Result after this plan: 189 run, 184 passed, 5 skipped. After the FIX-PLAN
commits: 211 run, 206 passed, 5 skipped, about 40 s.

### Phase 0: safety net

The refactor moves code that has no tests. Add them first, against the current code.

| Step | Work |
|---|---|
| 0.1 | `backend/tests_api_contract.py`: one test per untested endpoint group listed in API 6.3 (companies with the 409 and `force` paths, taxes, dashboard, customer profile and actions, product list, detail, update, bulk delete, quote list filters, form options, selectors) |
| 0.2 | Payload shape tests: for each detail and list payload, assert the exact key set (and nested key sets) documented in API 3.0 |
| 0.3 | Error shape tests: one per row of the error table in API 1.5 |
| 0.4 | Record the baseline: test count and runtime |

Exit: the new tests pass on unchanged code.

### Phase 1: foundations

| Step | Work |
|---|---|
| 1.1 | Create `backend/services/__init__.py`, `errors.py`, `_common.py`. Confirm the legacy command and the transfer window still import |
| 1.2 | Create `backend/api_errors.py` and set `EXCEPTION_HANDLER`. Unit-test each mapping in section 4.1 |
| 1.3 | Create `backend/payloads/common.py` from `api_payloads.py`; make `api_payloads.py` re-export it |
| 1.4 | `backend/tests_services.py` with tests for the helpers in section 4.2 |

Exit: no behaviour change; all tests pass.

### Phase 2: extract the domains (behaviour-preserving)

One domain per commit, in this order (least coupled first): taxes, customers, companies, products,
quotes, sales orders, delivery notes, invoices, dashboard, print templates.

For each domain:

1. Move the payload helpers to `backend/payloads/<domain>.py`.
2. Move validation, rules and ORM work to `backend/services/<domain>.py`, as the functions in
   section 5. Keep messages and status codes identical. Where today's behaviour is a listed defect,
   keep the defect for now and mark it with a comment naming the fix id.
3. Rewrite the view methods as adapters (section 4.5).
4. Add direct service tests for the main path and each rule.
5. Run the full suite.

Exit: every view module in the "changed files" list has no ORM writes and no rule logic; the
contract tests from phase 0 pass unchanged.

### Phase 3: accuracy fixes

Section 7. One commit per fix, each with a regression test at service level and, where the HTTP
result changes, an updated contract test.

### Phase 4: clean-up

| Step | Work |
|---|---|
| 4.1 | Delete `backend/views/api_payloads.py` once nothing imports it |
| 4.2 | Remove the stale "not wired" comments (API 7.4 #36) and the stale conversion comment (API 7.5) |
| 4.3 | Set `__all__` in every service module; set `SERVICE_API_VERSION = 1` |
| 4.4 | Update `docs/code/backend-api.md` and `docs/code/backend-data-layer.md`: new layout, removed defects |

`backend/froms.py` and the unused `quote_form` and `quote_item_form` stay until the OCR feature is
removed, because the OCR views import through the shim.

### Phase 5: agent integration points

Done when the agent module's first milestone starts (SPEC.md section 15):

| Step | Work |
|---|---|
| 5.1 | `INSTALLED_APPS += ["agent"]`; `path("api/agent/", include("agent.api.urls"))` in `main/urls.py` above the catch-all |
| 5.2 | SQLite options (section 8). Done early, in FIX-PLAN commit 8 |
| 5.3 | `req.txt` and `QuoteX.spec` additions |

---

## 7. Accuracy fixes (phase 3)

"Contract" says what the React app could notice.

| Id | Defect today | Source | Fix in the service | Contract |
|---|---|---|---|---|
| F1 | A JSON array body returns 500 on most write endpoints | API 7.1 #3 | `require_mapping` at the top of every write | 500 becomes 400 `{"detail": "Request body must be a JSON object."}` |
| F2 | Deleting a product used only by sales order, delivery note or invoice lines returns 500 | API 7.1 #1 | Guard checks all four line tables | 500 becomes 400 with a "used on documents" message |
| F3 | Bulk delete counts unknown and duplicate ids as deleted; a string `ids` is read character by character | API 7.1 #2, 3.5 | De-duplicate, require a list of integers, count real rows, report `not_found` | Response gains `not_found`; `deleted` becomes accurate |
| F4 | `unit_price: "NaN"` returns 500; money is stored unrounded | API 7.1 #4, Data 12 #11 | `to_money` rejects non-finite values and quantises unit, cost and total | 500 becomes 400 item error; stored values have two places |
| F5 | `quantity: 1.9` is silently stored as 1 | API 7.1 #5 | `to_positive_int` rejects non-integers | 400 item error instead of a silent change |
| F6 | Deleting a customer referenced by a sales order or invoice returns 500 | API 7.2 #14 | Guard covers quotes, sales orders and invoices | 500 becomes 400 |
| F7 | A quote invoiced through its sales order can be invoiced again directly | API 7.1 #12 | The quote path also checks for an invoice on the quote's sales order | Second request gets the existing 400 duplicate response |
| F8 | Fulfil, unfulfil, deliver, undeliver and mark-unpaid answer 400 "already ..." for unknown ids | API 7.1 #13 | Fetch first; `NotFound` when missing | 400 becomes 404 for unknown ids only |
| F9 | A tax or company write without `is_active` deactivates the record; multipart tax bodies fail | API 7.1 #9, #10, #11 | Create defaults to active; update keeps the current value when the key is absent; `QueryDict` is read correctly | None for the React app, which always sends `is_active` |
| F10 | Quote create and update turn any exception into 400 with the exception text | API 7.3 #29 | Remove the catch-all; expected failures are `ValidationFailed` | Server faults become 500 and are logged, with no internal text in the response |
| F11 | Two simultaneous conversions can raise `IntegrityError` (500) | API 7.2 #20 | Catch the constraint error and raise the normal "already converted" `RuleViolation` | 500 becomes 400 |
| F12 | A quote can be edited after it was converted; downstream documents then disagree with it, and F2 and F6 become reachable | API 7.2 #15, Frontend core 12 #6 | `update_quote` refuses when a sales order, delivery note or invoice exists: "Quote is locked because it has been converted. Revert the linked documents to edit it." | **Behaviour change.** The Edit Quote button still shows for converted quotes and will now produce this message. Hiding the button is a small follow-up in the frontend |
| F13 | `tax_rate` defaults to the float `0.00`, which can raise `TypeError` on a new instance | Data 12 #6 | `Decimal("0.00")` on the three models, migration `0041` (default only, no data change) | None |
| F14 | The tax list envelope has no `page_size` | API 1.6 | `page_envelope` always includes it | Additive |
| F15 | Unknown `/api/...` paths return the SPA shell with 200 | API 7.1 #6 | In `main/frontend_views.py`, return JSON 404 when the path is `api` or starts with `api/` (done, FIX-PLAN commit 9) | 200 HTML becomes 404 JSON for mistyped API URLs |
| F16 | Product create reports the same `__all__` message twice | API 7.4 #49 | `form_errors` removes duplicates | One message instead of two |

F12 is the only fix that changes what a user can do. It is isolated in one commit so it can be
dropped or postponed without affecting the rest. F15 touches a file outside `backend/`; the owner
accepted it in the fix plan, and it is now applied.

### 7.1 Known issues deliberately left out

These are real, but they are not part of the shared service layer and are not needed by the agent:
login throttling and the `remember_me` check, logout with an expired session, unauthenticated
`/media/`, the committed `SECRET_KEY` fallback, the DEBUG `/static/` route, the browsable API,
dashboard revenue ignoring status, the absence of delivered-quantity tracking, the legacy import
and `populate_data` bugs, and everything in the OCR feature.

---

## 8. Settings changes

| Setting | Change | Why |
|---|---|---|
| `REST_FRAMEWORK["EXCEPTION_HANDLER"]` | `"backend.api_errors.exception_handler"` | One place maps service errors to HTTP (phase 1) |
| `DATABASES["default"]["OPTIONS"]` | `{"timeout": 20, "transaction_mode": "IMMEDIATE"}` (applied, FIX-PLAN commit 8; both names confirmed in Django 5.2.3) | The agent writes from a background thread while requests write from server threads. A longer busy timeout and immediate write transactions avoid "database is locked" errors under that load, and serialise check-then-insert rules such as the quote-path duplicate-invoice check (FIX-PLAN B3) |
| `LOGGING` | `django.request` errors to a stderr `StreamHandler`, no DEBUG filter (applied, FIX-PLAN commit 10) | Django's defaults only print with DEBUG on or mail ADMINS (none), so unexpected 500s were logged nowhere. The launcher points stderr at `QuoteX.log` in windowed builds |
| `INSTALLED_APPS` | add `"agent"` | Phase 5 |

Write-ahead logging (`PRAGMA journal_mode=WAL`) would help further, but it adds `-wal` and `-shm`
files beside `db.sqlite3`, which changes the backup advice in the user manual. It is not part of
this plan.

---

## 9. Testing

| Layer | Where | What |
|---|---|---|
| HTTP contract | `backend/tests_api_contract.py` plus the existing five test modules | Status codes, body shapes, error shapes. Written in phase 0, unchanged through phase 2, edited only by the fixes in phase 3 |
| Services | `backend/tests_services.py` (split per domain if it passes 400 lines) | Each function's main path, each rule, each `ServiceError`. No HTTP client |
| Fix regressions | Same files | One test per F-id, named after it |
| Layer rules | `backend/tests_services.py` | An import scan: no module in `backend/services/` imports `rest_framework`, `backend.views` or `agent`; no view module calls `.save()`, `.delete()`, `.create(` or `bulk_create` |

The agent's own tests (SPEC.md section 17) add the coverage check that ties each exported service
function to a tool.

---

## 10. Risks

| Risk | Mitigation |
|---|---|
| A moved function changes a response in a way no test sees | Phase 0 shape and error tests before any move; one domain per commit; manual pass through each screen after phase 2 |
| The frontend depends on a defect that phase 3 removes | Each fix is one commit with its contract effect listed in section 7; F9 was checked against the frontend docs (it always sends `is_active`); F12 is flagged for sign-off |
| Service signatures prove wrong once agent tools are written | Phase 2 ends before the agent's write tools start (SPEC.md M2); `SERVICE_API_VERSION` stays 1 until the agent's first release, so signatures can still move freely until then |
| The global exception handler changes responses for the OCR views | It only handles `ServiceError`, which those views never raise |
| Background-thread writes collide with request writes on SQLite | Section 8 options; services keep transactions short |
| The packaged build misses the new package | `collect_submodules("backend")` already covers `backend.services` and `backend.payloads`; verify with one built exe after phase 2 |

---

## 11. Definition of done

- All ten view modules in section 3.2 contain only request reading, one or two service calls, and
  a payload call.
- The 64 functions in section 5 exist, are listed in `__all__`, and have direct tests.
- The original 91 tests pass (86 passed, 5 skipped); the phase 0 tests pass with only the edits
  named in section 7.
- Every fix in section 7 that was accepted has a regression test.
- The layer-rule test passes.
- `docs/code/backend-api.md` and `docs/code/backend-data-layer.md` describe the new layout.
- A built `QuoteX.exe` starts, and each screen loads and saves.
