# QuoteX service layer: fix plan for the review findings

Status: executed on 2026-11-10. All 17 commits are on `codex/service-layer` (`25dfc54` to
`6f11250`, 45 commits above `c584e50`); the suite ran 211 tests, 206 passed, 5 skipped, in about
40 s. Notes marked **Executed** below record where the work differed from the plan. The built exe
has not been run; that check stays with the owner.
Companion document: [PLAN.md](PLAN.md) (the refactor this plan follows up on).
Scope: branch `codex/service-layer`, 28 commits above `c584e50`. Four reviewers found no Critical
issues; this plan covers what they did find. Every finding below was re-read in the code by the
planner. The test suite was not run while planning, so the test totals in section 5 are projected.

Conventions kept from PLAN.md: one fix per commit, each with a regression test at service level
and, where the HTTP result changes, a contract test. No OCR file, `launcher.py`, `QuoteX.spec` or
`build_exe.ps1` is touched.

---

## 1. Verdicts

| Id | Finding | Verdict | Location / note |
|---|---|---|---|
| A1 | F12 test does not cover the delivery-note lock | Confirmed | `backend/tests_services_quotes.py:205-231`. Lock clauses at `backend/services/quotes.py:100-104`. HTTP test at `tests_api_quote_fixes.py:68` covers a sales order only |
| A2 | Bulk delete key fallback regressed | Confirmed | `backend/views/api_product_views.py:42`. Old code: `c584e50:backend/views/api_product_views.py:107`. React sends only `{ids}` (`frontend/src/api/products.ts:65`) |
| A3 | Bulk delete over about 8,191 ids returns 500 | Confirmed | `backend/services/products.py:105-111` (the UNION sends 4N parameters). The existence query (:138) and the delete (:140) send N each, limit 32,766, same as the old code |
| A4 | `backend.services` does not import its domains | Confirmed, plus a packaging risk | Eager imports would load `backend.models`. PyInstaller's `collect_submodules("backend")` (`QuoteX.spec:59-69`) imports each package without `django.setup()`, so an eager import would fail there and drop every `backend.services.*` submodule from the build. No circular-import risk found |
| A5 | `list_quotes` N+1 on `tax_profile` | Confirmed | `backend/services/quotes.py:40`; `Quote.tax_amount()` reads `tax_profile` (`models.py:162-166`) |
| B1 | Bad ids and selector arguments raise raw errors | Confirmed | `backend/services/_common.py:51-56`, `customers.py:39` (`ordering.strip()`), `customers.py:49` and `products.py:47` (`[:limit]`) |
| B2 | `mark_invoice_paid` null handling lives in the view | Confirmed | View `api_invoice_views.py:57-62`; service `invoices.py:140-166` |
| B3 | Quote-path duplicate-invoice check has no constraint | Confirmed | `invoices.py:79-88`, `:114-120`. The admin can already create duplicate `quote_id` rows |
| B4 | `create_quote` parses outside its transaction | Confirmed | `quotes.py:87-93` |
| B5 | PLAN.md 4.2 says `ValidationFailed` for `require_mapping` | Confirmed (doc error) | `docs/ai-agent/PLAN.md:153`. The code is right |
| B6 | Views import the private `_common.require_mapping` | Confirmed | `api_product_views.py:9`, `api_delivery_note_views.py:9`, `api_invoice_views.py:9`, `api_print_preset_views.py:8` (which also raises `RuleViolation` itself at :12-16) |
| C1 | No HTTP test for F2, F6, F9, F16 | Confirmed | Service tests exist |
| C2 | No `NotFound` tests for about 25 functions; quote-input messages unasserted | Confirmed | Messages in `_quote_input.py:179-292` |
| C3 | Architecture test checks the export count, not names | Confirmed | `tests_services_architecture.py:38-49` |
| C4 | `test_error_shapes` asserts after the loop | Confirmed | `tests_api_contract.py:286` |
| C5 | Stale docs | Confirmed, wider than reported | `architecture.md:122,125,128`; `frontend-core.md:850,856,873`; `frontend-features.md:829,843,845,912`; `backend-api.md:874,974`; `backend-data-layer.md` has 12 old-view citations |
| D1 | F11 matches the exact SQLite message | Real but low value | `sales_orders.py:98`, `invoices.py:115` |
| D2 | `to_money` rounding and underscores | Not a regression | Django rounded stored values half-even before F4; `forms.DecimalField` also accepts `"1_0"` |
| D3 | Payload duplication, mixed `__all__` types, mixed import styles | Confirmed | `payloads/delivery_notes.py:12`, `payloads/invoices.py:14` |
| D4 | Unexpected 500s are logged nowhere outside DEBUG | Confirmed | Django's default handler is `mail_admins` only, and there are no ADMINS |

---

## 2. Commits, in order

### Editing `main/settings.py` (commits 8 and 10)

The file has uncommitted comment-only edits around lines 26-32. Keep them out of the commits:

1. `git stash push -m settings-wip -- main/settings.py`
2. Edit, run the tests, `git add main/settings.py`, `git commit`
3. `git stash pop`
4. Confirm `git diff main/settings.py` shows only the comment hunks.

### Commit 1: Cover each F12 lock clause separately (A1)

First, because commits 4 and 5 edit `quotes.py`.

- `tests_services_quotes.py`: rewrite `test_update_quote_requires_all_linked_documents_to_be_reverted`.
  Loop over three builders (sales order, delivery note, invoice). In a `subTest` for each: create
  only that document, assert `RuleViolation` with the lock message, assert the company and the item
  are unchanged, delete the document. After the loop the update succeeds.
  **Executed** (`25dfc54`): each subtest uses its own quote and checks that the update succeeds
  once its document is deleted. With one shared quote, a missing clause let the update through and
  the changed quote then failed the next subtest too, so the mutation check blamed two clauses.
- `tests_api_quote_fixes.py`: extend `test_put_and_patch_refuse_converted_quote` to loop over
  `api_quote_convert_to_sales_order`, `api_quote_convert_to_delivery_note` and
  `api_quote_convert_to_invoice`, each on a fresh quote. PUT and PATCH both return 400 with the
  exact lock body.
- New tests: 0. HTTP risk: none.

### Commit 2: Restore the bulk-delete key fallback (A2)

- `api_product_views.py:42`: `product_ids = body.get("ids") or body.get("selected_products") or []`.
  `{"ids": "12"}` is truthy, so it still reaches the service and gets "Invalid product ids." (F3 kept).
- New module `backend/tests_api_catalog_fixes.py`, test
  `test_bulk_delete_reads_ids_then_selected_products`:
  - `{"ids": [], "selected_products": [p]}` returns 200 `{"deleted": 1, "blocked": 0, "not_found": 0}`
  - `{"ids": None}` returns 400 `{"detail": "No products selected for deletion."}`
  - `{}` returns the same 400
  - `{"selected_products": [q]}` returns 200
- New tests: +1. HTTP risk: restores the pre-branch behaviour.

### Commit 3: Batch product id queries in bulk delete (A3)

- `products.py`:
  - `_ID_BATCH = 500`, `_LINE_MODELS = (QuoteItem, SalesOrderItem, DeliveryNoteItem, InvoiceItem)`,
    `_batches(ids)` yielding sorted slices.
  - `_used_product_ids(ids)`: one `values_list` query per model per batch, no UNION, collected in a set.
  - `_existing_product_ids(requested)`: keeps the `integer_field_range` filter, batched.
  - `_delete_batch(batch)`: `Product.objects.filter(pk__in=batch).delete()[1].get(Product._meta.label, 0)`.
  - `delete_products` sums `_delete_batch` over `_batches(existing - blocked)`. `delete_product` is unchanged.
- `tests_services_products.py`:
  - `test_bulk_delete_handles_more_ids_than_one_sqlite_query_allows`: 9,000 products plus one
    unknown id, expect `(9000, 0, 1)`.
  - `test_bulk_delete_counts_stay_exact_across_batches`: `_ID_BATCH` patched to 2, five products
    (one on a quote line, one on an invoice line) plus one unknown id, expect `(3, 2, 1)`.
- New tests: +2. HTTP risk: none (a 500 becomes the old 200).
- **Executed** (`d63d71a`): as planned. Before the change the 9,000-id test failed with
  `OperationalError: too many SQL variables`.

### Commit 4: Load quote tax profiles with the list page (A5)

- `quotes.py:40`: `select_related("customer_profile", "tax_profile")`.
- Test `test_list_quotes_loads_tax_profiles_with_the_page`: three taxed quotes,
  `assertNumQueries(3)` around listing and calling `total()` on each item. Before the fix it is 6.
  **Executed** (`cf20fab`): confirmed, 6 before and 3 after.
- New tests: +1. HTTP risk: none.

### Commit 5: Parse new quotes inside their transaction (B4)

- `create_quote`: move `_quote_input.parse(require_mapping(data))` and `Quote()` inside
  `with transaction.atomic():`, as `update_quote` does.
- Test `test_create_quote_parses_inside_its_transaction`: a spy on `_quote_input.parse` records
  `len(connection.atomic_blocks)`; assert baseline depth + 1.
- New tests: +1. HTTP risk: none.

### Commit 6: Express keep-or-clear payment fields in the invoice service (B2)

- `invoices.py`: private sentinel `_KEEP`. New signature
  `mark_invoice_paid(invoice_id, payment_method=_KEEP, payment_reference=_KEEP)`.
  `_payment_value`: `_KEEP` keeps the stored value, `None` becomes `""`, anything else goes through
  the existing string and length checks. Docstring: "Omit an argument to keep the stored value;
  pass None or "" to clear it."
- `api_invoice_views.py:57-62`: pass through the keys present in the body, with no null mapping.
- `SERVICE_API_VERSION` stays 1 (no agent release yet). Record the change in PLAN.md 5.8.
- **Executed** (`c37375d`): as planned. The HTTP test passed before the change (it pins the
  current behaviour); the service test failed.
- Tests:
  - Service: `test_mark_paid_keeps_omitted_and_clears_null_payment_fields`.
  - HTTP (`tests_api_document_fixes.py`): `test_mark_paid_null_clears_and_omitted_keeps_payment_fields`.
- New tests: +2. HTTP risk: none; the HTTP test pins today's behaviour.

### Commit 7: Reject malformed ids and selector arguments in services (B1)

- `_common.get_or_not_found`: raise `NotFound(model_name)` unless every lookup value has
  `type(value) is int` (rejects bools, floats, strings, lists, `None`).
- New `_common.to_limit(limit)`: `None` stays `None`; a non-negative int (not bool) is returned;
  anything else raises `ValidationFailed({"limit": ["Enter a non-negative integer."]})`. Used by
  `customers.search_customers` and `products.search_products`.
- `list_customers`: `ordering = ordering.strip().lower() if isinstance(ordering, str) else ""`.
- Tests in `tests_services.py`:
  - `test_get_or_not_found_rejects_non_integer_ids`
  - `test_selector_arguments_are_validated`
- New tests: +2. HTTP risk: none (`<int:>` routes; views pass the default limit).

### Commit 8 (owner decision): Serialise SQLite writers (B3, PLAN.md section 8)

- `main/settings.py`, `DATABASES["default"]`:
  `"OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"}`. Both names are valid in the
  installed Django 5.2.3.
- Test `test_sqlite_write_transactions_begin_immediately` in `tests_services.py`.
- No race test: the in-memory test database uses table locks, so a threaded test would be flaky.
- **Executed** (`ec17f55`, subject "Serialise SQLite writers with immediate transactions (B3)"): the
  test is a `TransactionTestCase` (inside `TestCase` every `atomic` is a savepoint). It captures the
  first query of a write transaction (`BEGIN IMMEDIATE`) and reads `PRAGMA busy_timeout` (20000).
  A short comment in `settings.py` explains the options. The stash procedure worked without
  conflicts.
- New tests: +1. HTTP risk: none; GETs open no `atomic` block, so readers are not blocked.

### Commit 9 (owner decision): Return JSON 404 for unknown API paths (F15)

- `main/frontend_views.py`, top of `serve_frontend`:
  `if catch == "api" or catch.startswith("api/"): return JsonResponse({"detail": "Not found."}, status=404)`.
- Test `test_f15_unknown_api_path_returns_json_404` in `tests_api_contract.py`.
- **Executed** (`b5fe457`): the test points `FRONTEND_DIST_DIR` at a temporary build with an
  `index.html`, checks `/api`, `/api/` and two deeper paths, and checks that a SPA route still gets
  `index.html`. Responses are closed through `addCleanup` before the directory is removed, because
  on Windows an open `FileResponse` keeps the file locked.
- New tests: +1. HTTP risk: mistyped API URLs change from 200 HTML to 404 JSON.

### Commit 10: Log unexpected request errors outside DEBUG (D4)

- `main/settings.py`: a `LOGGING` block (version 1, `disable_existing_loggers: False`), a `stderr`
  `StreamHandler` with no filters, and logger `django.request` at ERROR with `propagate: False`.
  The launcher already points stderr at `QuoteX.log` in windowed builds.
- Test `test_request_errors_have_a_debug_independent_handler`.
- **Executed** (`97aafd8`): the handler also has a timestamp formatter. Side effect: the two tests
  that provoke a 5xx on purpose (`test_unhandled_error_is_html` and the OCR provider 502 test) now
  print one `ERROR django.request` line each into the test output. They still pass.
- New tests: +1. HTTP risk: none.

### Commit 11: Expose service domains lazily from the package (A4)

- `backend/services/__init__.py`: keep `SERVICE_API_VERSION = 1`; `_DOMAINS` tuple;
  `__all__ = ("SERVICE_API_VERSION", *_DOMAINS)`; a PEP 562 `__getattr__` that returns
  `importlib.import_module(f"{__name__}.{name}")` for names in `_DOMAINS`; `__dir__` lists both.
  Never import the `legacy_*` modules.
- Test `test_package_import_is_light_and_never_loads_tkinter` in `tests_services_architecture.py`,
  run in a subprocess: import `backend.services` and assert `backend.models` is not loaded; call
  `django.setup()`; fetch every domain by attribute; assert `tkinter` and
  `backend.services.legacy_import` are not in `sys.modules`.
  **Executed** (`2359bcb`): `subprocess.run([sys.executable, "-c", script])` with the repository as
  `cwd` and `DJANGO_SETTINGS_MODULE` set worked on Windows unchanged. The test also checks that
  `services.legacy_import` raises `AttributeError` and that `dir()` lists every name in `__all__`.
  PyInstaller's `collect_submodules("backend.services")` was run by hand (no build) and returned all
  16 submodules.
- New tests: +1. HTTP risk: none.

### Commit 12: Read request bodies through a public adapter helper (B6)

- `backend/services/errors.py`: `NOT_A_JSON_OBJECT = "Request body must be a JSON object."`, used
  by `_common.require_mapping`.
- New `backend/views/_request.py`: `request_object(request)` and
  `required_query_param(request, name)` (moved from the print-preset view).
- The four views use the helper and drop their `_common` and `errors` imports.
- Test `test_adapters_use_only_public_service_modules`.
- **Executed** (`39a0d7c`): the test also scans `views/_request.py`.
- New tests: +1. HTTP risk: none.

### Commit 13: Tidy payload and service module conventions (D3)

- `payloads/common.py`: `sales_order_ref(order)`; remove both `_sales_order_brief` copies.
- `__all__` becomes a tuple in `dashboard`, `delivery_notes`, `invoices`, `print_templates`.
- Absolute `backend.` imports in `views/api_dashboard_views.py`, `views/api_print_preset_views.py`,
  `services/dashboard.py`, `services/print_templates.py`.
- Architecture test gains `assertIsInstance(domain.__all__, tuple)`.
- **Executed** (`9e57942`): `payloads/quotes.sales_order_brief(quote)` now delegates to
  `sales_order_ref` as well (the same shape a third time), and the print-preset view imports
  `backend.views._request` absolutely.
- New tests: 0. HTTP risk: none.

### Commit 14: Pin HTTP results of F2, F6, F9 and F16 (C1)

Four tests in `tests_api_catalog_fixes.py`:

- `test_f2_product_on_document_lines_returns_400`
- `test_f6_customer_with_invoice_returns_400`
- `test_f9_multipart_tax_create_and_update_keep_activation`
- `test_f16_product_form_error_reported_once`

New tests: +4.

**Executed** (`9045958`): the F2 test covers sales order, delivery note and invoice lines; the F6
test covers a customer with only an invoice and one with only a sales order.

### Commit 15: Table-driven not-found and quote-input tests (C2)

- New `backend/tests_services_not_found.py` with a `CASES` table of
  `(domain, operation, args, model_name)`:
  - `test_unknown_and_malformed_ids_raise_not_found` loops over `(999_999, "1", True, 1.5, [1], None)`.
  - `test_every_id_operation_has_a_case` inspects every operation in `__all__` and requires any
    with a parameter ending in `_id` to be in `CASES`.
  - Wrong-owner rows for `update_customer_action` and `delete_customer_action`.
- `tests_services_quotes.py`: `test_create_quote_reports_each_input_error`, a table asserting the
  exact `errors` dict for each quote-input message, and that no quote was created.
- **Executed** (`dee4a0f`): the quote-input messages are at `_quote_input.py:43-156` (the file has
  157 lines; the 179-292 range in section 1 is wrong). `CASES` has 40 rows. The wrong-owner rows
  run inside `test_unknown_and_malformed_ids_raise_not_found`, which keeps the count at +3.
- New tests: +3.

### Commit 16: Check exported names and payload imports (C3)

- Replace the count check with equality against an explicit `EXPECTED_OPERATIONS` dict (the 64
  names in PLAN.md section 5).
- `test_payloads_have_no_service_or_adapter_dependencies`: AST scan.
- **Executed** (`9b21395`): the export test also checks the domain order against the expected
  dict. The payload scan forbids `rest_framework`, `backend.views`, `backend.services`,
  `backend.api_errors` and `agent`.
- New tests: +1.

### Commit 17: Assert each error detail inside the loop (C4)

- Add an expected-detail column to the `test_error_shapes` cases, assert inside the loop, delete
  line 286.
- **Executed** (`6f11250`): the extra column holds the expected value of the first key in each
  shape (the `detail` string, or the field's message list).
- New tests: 0.

### Docs step (not a commit; `docs/` is untracked)

- `PLAN.md`: 3.2 (`__init__` exposes domains lazily), 4.2 (`require_mapping` raises
  `RuleViolation`, B5), 4.3 (underscore wording), 5.8 (`mark_invoice_paid` semantics), section 8
  and F15 status, test counts.
- `architecture.md:122-128`: list `services/` and `payloads/`, drop `api_payloads.py`.
- `frontend-core.md`, `frontend-features.md`: re-point the `api_payloads.py` and view citations to
  `backend/payloads/` and the service modules; update the F12 note.
- `backend-api.md`: new "Ran N tests" line in 6.1; delete the `# Free chain` bullet in 7.5; add a
  banner saying `api_*_views.py:N` citations refer to commit `c584e50`.
- `backend-data-layer.md`: re-point the 12 view citations.

---

## 3. Design decisions

| Item | Decision | Reason | Owner decision |
|---|---|---|---|
| B2 | Private sentinel default | "Omitted" and "explicit null" map the same way for both adapters, and the rule lives in the service | No |
| B3 | `transaction_mode: IMMEDIATE` plus `timeout: 20`, applied now | The only option that covers the cross-path race, and it needs no migration. `select_for_update` does nothing on SQLite. A unique constraint on `Invoice.quote` would not cover the cross-path race, and its migration could fail on a database that already has duplicates | Yes |
| B6 | A views-side `_request.py` helper | Those services take scalar arguments; unpacking the body is adapter work | No |
| A4 | Lazy PEP 562 access | The package import stays free of model loading, so the PyInstaller collection keeps working | No |
| B1 | Non-int ids raise `NotFound` | Matches what HTTP does with `<int:>` routes; coercing types belongs in the agent adapter | No |
| D1 | Keep the exact message match | SQLite-only project; re-querying after any `IntegrityError` could mislabel unrelated errors | No |
| D2 | Keep half-even rounding and underscores | Matches how Django rounded stored values before F4, and matches `forms.DecimalField` | Yes (rounding mode) |
| F15 | Include it | Five lines; the agent UI needs JSON errors | Yes |
| Built exe | Run once after commit 11 | Confirms the lazy package is collected | Yes (timing) |

Fallback for B3 if IMMEDIATE is declined: `UniqueConstraint(fields=["quote"],
condition=Q(quote__isnull=False))` in migration 0042, plus a `backend_invoice.quote_id` match in the
F11 handler. First check the real database for duplicates:
`SELECT quote_id, COUNT(*) FROM backend_invoice WHERE quote_id IS NOT NULL GROUP BY quote_id HAVING COUNT(*) > 1`.

---

## 4. Not recommended

- Changing the F11 detection (D1).
- Rejecting underscores in `to_money` (D2).
- A unique constraint for B3, unless IMMEDIATE is declined.
- Raising `SERVICE_API_VERSION`: no agent has been released.
- Rewriting all 157 old-view citations in `backend-api.md`: the banner plus targeted fixes is enough.

---

## 5. Verification

After each commit:

- `.venv/Scripts/python.exe manage.py test backend`
- `.venv/Scripts/python.exe manage.py check`
- `.venv/Scripts/python.exe manage.py makemigrations --check --dry-run` (expect no changes)

Projected totals at the end: 211 run, 206 passed, 5 skipped (189 today plus 22 new). Subtract one
for each of commits 8 and 9 that is declined.

**Result:** 211 run, 206 passed, 5 skipped, 39.8 s (baseline: 189 run, 40.2 s). `check` and
`makemigrations --check --dry-run` were clean after every commit.

Mutation check for A1, after commit 1:

1. Remove the `or quote.delivery_notes.exists()` line from `update_quote` in
   `backend/services/quotes.py`.
2. Run `manage.py test backend.tests_services_quotes backend.tests_api_quote_fixes`. The
   delivery-note subtests of both tests must fail.
3. `git checkout -- backend/services/quotes.py`.
4. Repeat with the `or quote.invoices.exists()` line.

Other mutation checks:

- A4: add `from . import legacy_transfer_app` to `backend/services/__init__.py`; the subprocess test fails.
- A5: remove `"tax_profile"` from the `select_related`; `assertNumQueries` fails.
- B4: move the parse back outside the transaction; the spy test fails.

**Results:** every mutation failed the intended tests and nothing else, and each file was
restored. A1 delivery-note clause: the delivery-note subtests of both tests (3 failures). A1
invoice clause: the invoice subtests (3 failures). A4: the subprocess test (`tkinter` and
`legacy_import` loaded). A5: `6 != 3` queries. B4: atomic depth `[2] != [3]`. Extra checks:
dropping `SalesOrderItem` from the product guard fails the F2 HTTP test; an extra export or a
payload importing a service fails the commit 16 tests.

Final checks: `git diff main/settings.py` shows only the original comment edits, and
`git log --oneline c584e50..HEAD` lists 45 commits (28 + 17).
