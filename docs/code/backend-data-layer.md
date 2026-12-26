# QuoteX backend data layer

**Scope:** `backend/models.py`, `backend/migrations/`, `backend/forms/` (plus the `backend/froms.py` shim), `backend/admin.py`, `backend/apps.py`, `backend/services/`, `backend/management/commands/`, `backend/ai_crypto.py`, `backend/vlm_extract.py`.
Out of scope (documented elsewhere): views, `urls.py`, the `backend/print_presets/` package, and the `tests*.py` modules.

**Snapshot:** Service-layer implementation on `codex/service-layer`. Older line references describe the original layout.

**Verification performed while writing** (read-only against the real database, or against scratch copies in the session scratchpad):
- `manage.py makemigrations backend --check --dry-run` reports "No changes detected", so `models.py` matches the migration state.
- Replace-mode legacy import and `populate_data --clear` were executed against scratch copies of `db.sqlite3` to confirm the behaviour listed as verified in section 12. The real database was not modified.

---

## 1. Overview

QuoteX is a single-tenant quoting and sales-document system. The core document flow is:

```
Quote ──► QuoteItem                 priced lines, cost snapshot
  │
  ├──► SalesOrder (1:1 with Quote)  frozen tax rate, lines copied from the quote
  │       ├──► DeliveryNote         optional
  │       └──► Invoice (0..1)       optional, one per sales order
  │
  ├──► DeliveryNote                 optional "free chain" straight from the quote
  └──► Invoice                      optional "free chain" straight from the quote
```

Supporting records:
- `Company`: seller profiles (letterhead and legal details). Several may exist.
- `Tax`: tax profiles.
- `Product`: catalogue with cost and selling price.
- `Coustomer`: customers (name and phone only; the misspelling is in the code).
- `CustomerAction`: follow-up tasks per customer.
- `DocumentCounter`: per-year sequence numbers for SO, DN and INV documents.
- `UserAISettings`: per-user AI endpoint and encrypted API key.
- `PrintPreset`: per-user document template, one row per document type.

Conventions that apply across the layer:
- **No stored header totals.** Subtotal, tax, total, cost and profit are methods that sum line rows when called. Lines store `unit_price`, `cost_price` (a snapshot) and `quantity`. `total_price` is stored on the line and is not recomputed by the model.
- **Tax rates are fractions.** `0.15` means 15%. Tax-rate fields are `DecimalField(max_digits=5, decimal_places=4)`.
- **Money fields** are `DecimalField(max_digits=10, decimal_places=2)`. The quote service rounds item prices and totals before writing. Older rows and other writers can still contain values with higher precision (section 12, item 11).
- **Live versus frozen tax.** `Quote` reads its tax profile at call time. `SalesOrder` and `Invoice` use a `tax_rate` snapshot copied at conversion; their `tax_profile` FK is for reference only.
- **Protected deletes.** Almost every FK from a document to a business record uses `PROTECT`, so referenced quotes, customers, companies, products and sales orders cannot be deleted.

Framework settings that affect this layer:
- Database: SQLite at `BASE_DIR/db.sqlite3` (`main/settings.py:152-157`).
- `TIME_ZONE = 'UTC'`, `USE_TZ = True` (`main/settings.py:184`, `:188`).
- `DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'` (`main/settings.py:216`, `backend/apps.py:5`).
- The app `backend` is listed in `INSTALLED_APPS` (`main/settings.py:89`). `BackendConfig` (`backend/apps.py:4-6`) is picked up automatically because it is the only `AppConfig` in `apps.py`.
- There is no `ready()` hook and no signal receiver anywhere in the repo, so the layer has no implicit side effects on save.

---

## 2. Files in scope

| Path | Role |
|---|---|
| `backend/models.py` (542 lines) | All 16 models, their custom methods and the `Product` save-time validation. |
| `backend/migrations/0001` to `0041` | Schema history (section 10). `__init__.py` is empty. |
| `backend/forms/__init__.py` | Re-exports the seven form classes. |
| `backend/forms/company_forms.py`, `customer_forms.py`, `product_forms.py`, `quote_forms.py`, `tax_forms.py` | ModelForms (section 5). |
| `backend/froms.py` | Compatibility shim that re-exports the same form names. Still imported by several views. |
| `backend/admin.py` | Django admin registrations (section 9). |
| `backend/apps.py` | `BackendConfig`. |
| `backend/services/legacy_import.py` | Engine for importing data from the old QuoteX 0.2 SQLite database (section 6.1). |
| `backend/services/legacy_transfer_app.py` | Tkinter desktop UI on top of the engine (section 6.2). |
| `backend/management/commands/populate_data.py` | Development seed command (section 8). |
| `backend/management/commands/import_legacy.py` | CLI for the legacy transfer (section 8). |
| `backend/ai_crypto.py` | Fernet helpers for the stored AI API key (section 7.1). |
| `backend/vlm_extract.py` | Pydantic schemas and the LangChain call for AI product extraction (section 7.2). |

Notes on the layout:
- `backend/services/` is a Python package. The legacy import and transfer UI remain separate from the shared business operations.
- There is no `signals.py` module.

---

## 3. Models

Models are listed in dependency order. Line numbers are for the class definition and its methods.

### 3.1 Company (`backend/models.py:6-52`)

Seller profile used for letterhead and legal details. Quotes, sales orders and invoices each optionally reference one.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `name` | CharField(200) | required | verbose "Company Name" |
| `email` | EmailField | null, blank | Uniqueness is enforced only by `company_form` (section 5). |
| `phone` | CharField(15) | null, blank | |
| `tax_code` | CharField(50) | null, blank | |
| `commercial_registration` | CharField(100) | null, blank | |
| `terms` | TextField | null, blank | "Terms and Conditions". Added in migration 0023. |
| `street` | CharField(200) | null, blank | |
| `building` | CharField(50) | null, blank | |
| `area` | CharField(100) | null, blank | |
| `post_code` | CharField(20) | null, blank | |
| `add_no` | CharField(50) | null, blank | verbose "Add No" |
| `country` | CharField(100) | null, blank | |
| `city` | CharField(100) | null, blank | |
| `short_address` | CharField(300) | null, blank | |
| `website` | URLField | null, blank | |
| `logo` | ImageField | `upload_to='company_logos/'`, null, blank | The file lives in MEDIA. The DB stores the path. |
| `is_active` | BooleanField | default `True` | |
| `created_at` | DateTimeField | `auto_now_add` | |
| `updated_at` | DateTimeField | `auto_now` | |

- **Meta:** verbose names "Company" and "Companies". `ordering = ['-is_active', 'name']` (`:34-37`).
- **`__str__`:** returns `name` (`:39-40`).
- **`get_full_address()`** (`:42-52`): joins `building`, `street`, `area`, `city`, `post_code`, `country`, skipping empty values, with `", "`. `add_no` and `short_address` are not included.
- **Reverse accessors:** `quotes`, `sales_orders`, `invoices`.
- **save():** not overridden. No computed totals.

### 3.2 Tax (`backend/models.py:55-73`)

Tax profile referenced by quotes, sales orders and invoices.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `name` | CharField(100) | required | verbose "Tax Profile Name" |
| `rate` | DecimalField(5, 4) | required | verbose "Tax Rate (%)", but the value is a fraction (0.0875 = 8.75%). |
| `description` | TextField | null, blank | |
| `is_active` | BooleanField | default `True` | |
| `created_at` | DateTimeField | `auto_now_add` | |
| `updated_at` | DateTimeField | `auto_now` | |

- **Meta:** verbose names "Tax Profile" and "Tax Profiles". `ordering = ['-is_active', 'name']` (`:63-66`).
- **`__str__`** (`:68-69`): `f"{name} ({rate * 100}%)"`. Because `rate` is a Decimal, the output keeps its scale, for example `Sales Tax (8.7500%)`.
- **`get_percentage()`** (`:71-73`): returns `rate * 100`.
- **Reverse accessors:** `quotes`, `sales_orders`, `invoices`. Deleting a `Tax` sets those FKs to NULL (`SET_NULL`).

### 3.3 Product (`backend/models.py:76-130`)

Catalogue item. Pricing rules are enforced in `clean()` and `save()`.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `name` | CharField(100) | required | |
| `description` | TextField | blank, default `""` | |
| `product_type` | CharField(50) | blank, default `""` | Category. |
| `manfacturer` | CharField(100) | blank, default `""` | The misspelling is in the DB column name and is kept. |
| `model_number` | CharField(50) | blank, default `""` | |
| `cost_price` | DecimalField(10, 2) | required, no default | verbose "Cost Price (Base Price)" |
| `selling_price` | DecimalField(10, 2) | required, no default | verbose "Selling Price" |

- **No Meta** and no DB unique constraints.
- **`clean()`** (`:95-109`): raises `ValidationError` when `cost_price` is missing or `<= 0`, when `selling_price` is missing or `<= 0`, or when `selling_price < cost_price`. Equal prices are allowed.
- **`save()`** (`:111-114`): calls `self.clean()` and then `super().save()`. Every save validates, including `objects.create()`, admin saves and the seed command. `QuerySet.update()` bypasses it.
- **`profit_margin`** property (`:120-125`): `(selling - cost) / cost * 100` when cost is greater than 0, otherwise `0`.
- **`profit_amount`** property (`:127-130`): `selling - cost`.
- **`__str__`** (`:117-118`): returns `name`.
- **Reverse accessors** (no `related_name`): `quoteitem_set`, `salesorderitem_set`, `deliverynoteitem_set`, `invoiceitem_set`. All four FKs are `PROTECT`.

### 3.4 Quote (`backend/models.py:133-203`)

Priced offer to a customer. Totals are live.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `company_profile` | FK Company | `PROTECT`, null, blank, `related_name='quotes'`, verbose "Company" | Changed from CASCADE in 0028. |
| `customer_profile` | FK Coustomer | `PROTECT`, required, `related_name='quotes'` | |
| `quote_date` | DateTimeField | default `timezone.now` | |
| `created_at` | DateTimeField | `auto_now_add` | |
| `tax_profile` | FK Tax | `SET_NULL`, null, blank, `related_name='quotes'` | |
| `tax_rate` | DecimalField(5, 4) | default `Decimal("0.00")` | Manual fallback rate. See section 12. |
| `status` | CharField(20) | choices `active` / `accepted`, default `active` | |

- **No Meta.** No `updated_at`.
- **Reverse accessors:** `items` (QuoteItem), `sales_order` (SalesOrder, one-to-one), `delivery_notes`, `invoices`.
- **`__str__`** (`:157-158`): `"Quote for {customer.name} on {YYYY-MM-DD}"`.
- **`subtotal()`** (`:160-162`): sum of `items.total_price`. Returns the int `0` when there are no items.
- **`tax_amount()`** (`:164-168`): `subtotal * tax_profile.rate` when a profile is set and `is_active`; otherwise `subtotal * tax_rate`.
- **`get_effective_tax_rate()`** (`:170-174`): the same branch, returning the rate.
- **`get_effective_tax_rate_percentage()`** (`:176-178`): effective rate times 100.
- **`get_tax_display_name()`** (`:180-184`): the profile name when active, otherwise `"Manual Rate (x%)"`.
- **`total()`** (`:186-188`): `subtotal() + tax_amount()`.
- **`total_cost()`** (`:190-192`): sum of `item.item_cost_total`.
- **`total_profit()`** (`:194-196`): `subtotal() - total_cost()`. Pre-tax.
- **`profit_margin_percentage()`** (`:198-203`): `total_profit / total_cost * 100` when cost is greater than 0, otherwise `0`.

Quote is the only document where the tax profile's `is_active` flag is checked at read time. An inactive or deleted profile makes the quote fall back to its stored `tax_rate`, so totals change only when that stored rate differs from the profile's rate (section 12, item 14).

### 3.5 QuoteItem (`backend/models.py:206-235`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `quote` | FK Quote | `CASCADE`, `related_name='items'` | |
| `product` | FK Product | `PROTECT` | |
| `unit_price` | DecimalField(10, 2) | required | |
| `cost_price` | DecimalField(10, 2) | default `0` | Comment at `:210`: "Snapshot at quote time". The quote service sets it (`backend/services/_quote_input.py:112-116`). |
| `quantity` | PositiveIntegerField | required | `0` is allowed by the model and form. The quote service rejects it (`backend/services/_quote_input.py:138-151`). |
| `total_price` | DecimalField(10, 2) | required | Stored, not derived. |

- **No Meta.**
- **`__str__`** (`:215-216`): `"Quote for {product.name} - {quantity} units"`.
- **`item_cost_total`** property (`:218-223`): `quantity * cost_price` when `cost_price` is truthy, otherwise `0`.
- **`item_profit`** property (`:225-228`): `total_price - item_cost_total`.
- **`item_profit_margin`** property (`:230-235`): `item_profit / item_cost_total * 100` when cost is greater than 0, otherwise `0`.

### 3.6 Coustomer (`backend/models.py:238-244`)

Customer. The class name is misspelled. The table is `backend_coustomer`, and the misspelling is used across models, admin, forms, migrations and the legacy import. Renaming requires a migration and FK updates.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `name` | CharField(100) | required | verbose "Customer Name" |
| `phone` | CharField(15) | null, blank | verbose "Phone Number" |

- **No Meta.** `__str__` returns `name`.
- **Reverse accessors:** `quotes`, `sales_orders`, `invoices` (all `PROTECT`), and `actions` (`CASCADE`).
- Migrations 0007 and 0009 added email, address and tax-style fields. Migration 0009 removed `address`, 0014 removed `customer_code`, and 0024 removed the rest, so only name and phone remain.

### 3.7 CustomerAction (`backend/models.py:247-267`)

Follow-up task attached to a customer.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `customer` | FK Coustomer | `CASCADE`, `related_name='actions'` | |
| `title` | CharField(200) | required | verbose "Title" |
| `note` | TextField | blank, default `""` | |
| `done` | BooleanField | default `False` | verbose "Completed" |
| `due_date` | DateField | null, blank | |
| `created_at` | DateTimeField | `auto_now_add` | |
| `updated_at` | DateTimeField | `auto_now` | |

- **Meta:** verbose names "Customer Action" and "Customer Actions". `ordering = ["done", "due_date", "-created_at"]` (`:260-264`). The comment says open items come first, then by due date, newest first.
- **`__str__`** (`:266-267`): `"{title} ({customer.name})"`.

### 3.8 DocumentCounter (`backend/models.py:270-286`)

Sequence table for generated document numbers.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `doc_type` | CharField(10) | required | Values `"SO"`, `"DN"`, `"INV"` (comment only, no choices). |
| `year` | PositiveIntegerField | required | |
| `last_seq` | PositiveIntegerField | default `0` | |

- **Meta:** `unique_together = ("doc_type", "year")` (`:275-276`).
- **`next_number(doc_type)`** classmethod (`:278-286`):
  1. `year = timezone.now().year`. This is the UTC year. `timezone.now()` returns an aware UTC datetime whenever `USE_TZ` is true, whatever `TIME_ZONE` says (checked against Django 5.2.3).
  2. `get_or_create(doc_type=..., year=...)`.
  3. Sets `last_seq = F("last_seq") + 1` and saves with `update_fields=["last_seq"]`, so the increment runs in SQL.
  4. `refresh_from_db()`, then returns `f"{doc_type}-{year}-{last_seq:04d}"`, for example `SO-2026-0001`.
- Sales order, delivery note and invoice services allocate numbers inside the same transaction as the document and its lines.
- **No save() override.**

### 3.9 SalesOrder (`backend/models.py:289-348`)

Confirmed order created from a quote. Its totals use a frozen tax rate.

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `order_number` | CharField(20) | unique | Example `SO-2026-0001`. |
| `quote` | OneToOneField Quote | `PROTECT`, required, `related_name='sales_order'` | One sales order per quote. |
| `company_profile` | FK Company | `PROTECT`, null, blank, `related_name='sales_orders'` | |
| `customer_profile` | FK Coustomer | `PROTECT`, required, `related_name='sales_orders'` | |
| `tax_profile` | FK Tax | `SET_NULL`, null, blank, `related_name='sales_orders'` | Reference only (comment at `:310`). |
| `tax_rate` | DecimalField(5, 4) | default `Decimal("0.00")` | Frozen snapshot copied from the quote at conversion (comment at `:313`). |
| `status` | CharField(20) | choices `confirmed` / `fulfilled`, default `confirmed` | |
| `created_at` | DateTimeField | `auto_now_add` | |

- **No Meta**, so no ordering. **Reverse accessors:** `items`, `delivery_notes`, `invoice` (one-to-one).
- **`__str__`** returns `order_number`.
- **`subtotal()`** (`:324-326`): sum of `items.total_price`.
- **`tax_amount()`** (`:328-330`): `subtotal * tax_rate`, using the frozen rate only.
- **`get_effective_tax_rate()`** (`:332-334`): returns `tax_rate`.
- **`get_effective_tax_rate_percentage()`** (`:336-338`): rate times 100.
- **`get_tax_display_name()`** (`:340-344`): the profile name if `tax_profile` is set. It does not check `is_active`. Otherwise `"Manual Rate (x%)"`.
- **`total()`** (`:346-348`): `subtotal() + tax_amount()`.

### 3.10 SalesOrderItem (`backend/models.py:351-363`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `sales_order` | FK SalesOrder | `CASCADE`, `related_name='items'` | |
| `product` | FK Product | `PROTECT` | |
| `unit_price` | DecimalField(10, 2) | required | |
| `cost_price` | DecimalField(10, 2) | default `0` | "Snapshot at conversion time — parity with QuoteItem" (`:357`). |
| `quantity` | PositiveIntegerField | required | |
| `total_price` | DecimalField(10, 2) | required | Stored. |

- **`__str__`** (`:362-363`): `"{order_number}: {product.name} - {quantity} units"`.
- No computed properties. Unlike `QuoteItem`, a sales-order line has no cost or profit helpers.

### 3.11 DeliveryNote (`backend/models.py:366-394`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `delivery_number` | CharField(20) | unique | |
| `sales_order` | FK SalesOrder | `PROTECT`, null, blank, `related_name='delivery_notes'` | |
| `quote` | FK Quote | `PROTECT`, null, blank, `related_name='delivery_notes'` | "Free chain": a delivery note can be created straight from a quote (`:375-376`). |
| `status` | CharField(20) | choices `pending` / `delivered`, default `pending` | |
| `delivery_date` | DateTimeField | null, blank | |
| `received_by` | CharField(100) | blank, default `""` | |
| `created_at` | DateTimeField | `auto_now_add` | |

- **No Meta, no save() override.** Nothing ties `status` to `delivery_date`. Nothing requires `sales_order` or `quote` to be set, and nothing checks that they agree.
- **Reverse accessors:** `items`, `invoices`.
- **`__str__`** returns `delivery_number`.

### 3.12 DeliveryNoteItem (`backend/models.py:397-405`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `delivery_note` | FK DeliveryNote | `CASCADE`, `related_name='items'` | |
| `product` | FK Product | `PROTECT` | |
| `quantity` | PositiveIntegerField | required | No price fields. |

- **`__str__`** (`:404-405`): `"{delivery_number}: {product.name} - {quantity} units"`.

### 3.13 Invoice (`backend/models.py:408-491`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `invoice_number` | CharField(20) | unique | |
| `sales_order` | OneToOneField SalesOrder | `PROTECT`, null, blank, `related_name='invoice'` | At most one invoice per sales order. |
| `quote` | FK Quote | `PROTECT`, null, blank, `related_name='invoices'` | "Free chain" direct origin (`:417-418`). Not unique. |
| `delivery_note` | FK DeliveryNote | `PROTECT`, null, blank, `related_name='invoices'` | |
| `company_profile` | FK Company | `PROTECT`, null, blank, `related_name='invoices'` | |
| `customer_profile` | FK Coustomer | `PROTECT`, required, `related_name='invoices'` | |
| `tax_profile` | FK Tax | `SET_NULL`, null, blank, `related_name='invoices'` | "Kept for reference and auditing only; not used for calculations" (`:449`). |
| `tax_rate` | DecimalField(5, 4) | default `Decimal("0.00")` | Frozen snapshot copied from the quote (free-chain invoices) or the sales order at conversion (`:452`). |
| `status` | CharField(20) | choices `unpaid` / `paid`, default `unpaid` | |
| `paid_at` | DateTimeField | null, blank | |
| `payment_method` | CharField(50) | blank, default `""` | |
| `payment_reference` | CharField(100) | blank, default `""` | |
| `created_at` | DateTimeField | `auto_now_add` | |

- **No Meta.** **Reverse accessors:** `items`.
- **`__str__`** returns `invoice_number`.
- The methods mirror `SalesOrder` exactly: `subtotal()` (`:466-468`), `tax_amount()` using the frozen rate (`:470-472`), `get_effective_tax_rate()` (`:474-476`), `get_effective_tax_rate_percentage()` (`:478-480`), `get_tax_display_name()` (`:482-486`, no `is_active` check) and `total()` (`:488-490`).
- Nothing in the model sets `status` to `paid` or stamps `paid_at`. Those transitions happen outside the model layer.

### 3.14 InvoiceItem (`backend/models.py:493-499`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `invoice` | FK Invoice | `CASCADE`, `related_name='items'` | |
| `product` | FK Product | `PROTECT` | |
| `unit_price` | DecimalField(10, 2) | required | |
| `cost_price` | DecimalField(10, 2) | default `0` | |
| `quantity` | PositiveIntegerField | required | |
| `total_price` | DecimalField(10, 2) | required | |

- No `__str__`, so Django's default `InvoiceItem object (n)` is used. No properties.

### 3.15 UserAISettings (`backend/models.py:502-515`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `user` | OneToOneField `AUTH_USER_MODEL` | `CASCADE`, `related_name='ai_settings'` | `AUTH_USER_MODEL` is not overridden, so this is `auth.User`. |
| `base_url` | URLField(500) | blank, default `""` | OpenAI-compatible endpoint. |
| `model_id` | CharField(200) | blank, default `""` | |
| `encrypted_api_key` | TextField | blank, default `""` | A Fernet token. The plaintext key is never stored. |
| `created_at` | DateTimeField | `auto_now_add` | |
| `updated_at` | DateTimeField | `auto_now` | |

- **`__str__`** (`:514-515`): `f"AI settings for {user_id}"`.
- Encryption and hint generation live in `backend/ai_crypto.py` (section 7.1), not in the model.

### 3.16 PrintPreset (`backend/models.py:518-542`)

| Field | Type | Constraints / default | Notes |
|---|---|---|---|
| `owner` | FK `AUTH_USER_MODEL` | `CASCADE`, `related_name='print_presets'` | |
| `document_type` | CharField(20) | required | No choices on the model. Validated by the print_presets package. |
| `config` | JSONField | required | Not validated by the model (section 12). |
| `config_version` | PositiveSmallIntegerField | default `1` | |
| `created_at` | DateTimeField | `auto_now_add` | |
| `updated_at` | DateTimeField | `auto_now` | |

- **Meta:** `UniqueConstraint(fields=["owner", "document_type"], name="uniq_preset_owner_type")` (`:532-539`). `ordering = ["document_type", "id"]`.
- The comment at `:518-520` says there is one row per (owner, document_type). When no row exists, the factory default is used.
- **`__str__`** (`:541-542`): `f"{document_type} template ({owner_id})"`.

---

## 4. Entity-relationship diagram

Cardinality follows Mermaid conventions: the symbol next to an entity describes how many of that entity relate to one row of the other entity. `o` means zero, `|` means one, `{` means many. Only key attributes are shown.

```mermaid
erDiagram
    COMPANY {
        int id PK
        string name
    }
    TAX {
        int id PK
        string name
        decimal rate
        bool is_active
    }
    PRODUCT {
        int id PK
        string name
        decimal cost_price
        decimal selling_price
    }
    CUSTOMER {
        int id PK
        string name
        string phone
    }
    CUSTOMER_ACTION {
        int id PK
        int customer_id FK
        string title
        bool done
        date due_date
    }
    QUOTE {
        int id PK
        int company_profile_id FK
        int customer_profile_id FK
        int tax_profile_id FK
        datetime quote_date
        decimal tax_rate
        string status
    }
    QUOTE_ITEM {
        int id PK
        int quote_id FK
        int product_id FK
        decimal unit_price
        decimal cost_price
        int quantity
        decimal total_price
    }
    SALES_ORDER {
        int id PK
        string order_number UK
        int quote_id FK
        int company_profile_id FK
        int customer_profile_id FK
        int tax_profile_id FK
        decimal tax_rate
        string status
    }
    SALES_ORDER_ITEM {
        int id PK
        int sales_order_id FK
        int product_id FK
        decimal unit_price
        decimal cost_price
        int quantity
        decimal total_price
    }
    DELIVERY_NOTE {
        int id PK
        string delivery_number UK
        int sales_order_id FK
        int quote_id FK
        string status
        datetime delivery_date
    }
    DELIVERY_NOTE_ITEM {
        int id PK
        int delivery_note_id FK
        int product_id FK
        int quantity
    }
    INVOICE {
        int id PK
        string invoice_number UK
        int sales_order_id FK
        int quote_id FK
        int delivery_note_id FK
        int company_profile_id FK
        int customer_profile_id FK
        int tax_profile_id FK
        decimal tax_rate
        string status
        datetime paid_at
    }
    INVOICE_ITEM {
        int id PK
        int invoice_id FK
        int product_id FK
        decimal unit_price
        decimal cost_price
        int quantity
        decimal total_price
    }
    DOCUMENT_COUNTER {
        int id PK
        string doc_type
        int year
        int last_seq
    }
    AUTH_USER {
        int id PK
        string username
    }
    USER_AI_SETTINGS {
        int id PK
        int user_id FK
        string base_url
        string model_id
        text encrypted_api_key
    }
    PRINT_PRESET {
        int id PK
        int owner_id FK
        string document_type
        json config
    }

    COMPANY |o--o{ QUOTE : "company_profile (PROTECT)"
    CUSTOMER ||--o{ QUOTE : "customer_profile (PROTECT)"
    TAX |o--o{ QUOTE : "tax_profile (SET_NULL)"
    QUOTE ||--o{ QUOTE_ITEM : "items (CASCADE)"
    PRODUCT ||--o{ QUOTE_ITEM : "product (PROTECT)"
    QUOTE ||--o| SALES_ORDER : "quote, one-to-one (PROTECT)"
    COMPANY |o--o{ SALES_ORDER : "company_profile (PROTECT)"
    CUSTOMER ||--o{ SALES_ORDER : "customer_profile (PROTECT)"
    TAX |o--o{ SALES_ORDER : "tax_profile (SET_NULL, reference only)"
    SALES_ORDER ||--o{ SALES_ORDER_ITEM : "items (CASCADE)"
    PRODUCT ||--o{ SALES_ORDER_ITEM : "product (PROTECT)"
    SALES_ORDER |o--o{ DELIVERY_NOTE : "sales_order (PROTECT)"
    QUOTE |o--o{ DELIVERY_NOTE : "quote, direct chain (PROTECT)"
    DELIVERY_NOTE ||--o{ DELIVERY_NOTE_ITEM : "items (CASCADE)"
    PRODUCT ||--o{ DELIVERY_NOTE_ITEM : "product (PROTECT)"
    SALES_ORDER |o--o| INVOICE : "sales_order, one-to-one (PROTECT)"
    QUOTE |o--o{ INVOICE : "quote, direct chain (PROTECT)"
    DELIVERY_NOTE |o--o{ INVOICE : "delivery_note (PROTECT)"
    COMPANY |o--o{ INVOICE : "company_profile (PROTECT)"
    CUSTOMER ||--o{ INVOICE : "customer_profile (PROTECT)"
    TAX |o--o{ INVOICE : "tax_profile (SET_NULL, reference only)"
    INVOICE ||--o{ INVOICE_ITEM : "items (CASCADE)"
    PRODUCT ||--o{ INVOICE_ITEM : "product (PROTECT)"
    CUSTOMER ||--o{ CUSTOMER_ACTION : "actions (CASCADE)"
    AUTH_USER ||--o| USER_AI_SETTINGS : "ai_settings (CASCADE)"
    AUTH_USER ||--o{ PRINT_PRESET : "print_presets (CASCADE)"
```

`DOCUMENT_COUNTER` has no foreign keys. It is used only by `DocumentCounter.next_number()` to generate `order_number`, `delivery_number` and `invoice_number`.

---

## 5. Forms

`backend/forms/__init__.py:2-19` re-exports the seven form classes and lists them in `__all__`. `backend/froms.py:2-20` re-exports the same names. The services import the form modules directly (`backend/services/companies.py:8`, `customers.py:6`, `products.py:7`, `taxes.py:4`, each from `backend.forms.<domain>_forms`). Only the OCR import view still imports from `..froms` (`api_product_import_views.py:8`), which is why `froms.py` stays.

| Form (class, line) | Model | Fields | Validation |
|---|---|---|---|
| `tax_form` (`tax_forms.py:5`) | `Tax` | `name`, `rate`, `description`, `is_active` | `clean_rate` (`:34-40`): rejects `rate < 0` ("Tax rate cannot be negative.") and `rate > 1` ("Tax rate cannot exceed 100% (1.0)."). The widget hint says "e.g., 0.085 for 8.5%". |
| `product_form` (`product_forms.py:5`) | `Product` | `name`, `description`, `product_type`, `manfacturer`, `model_number`, `cost_price`, `selling_price` | `clean()` (`:43-60`): cost must be `> 0`, selling must be `> 0`, and selling must be `>= cost`. These are the same rules as `Product.clean()`, raised as non-field errors. |
| `customer_form` (`customer_forms.py:5`) | `Coustomer` | `name`, `phone` | `clean_name` (`:32-36`): name is required after stripping whitespace. Returns the stripped value. |
| `customer_action_form` (`customer_forms.py:39`) | `CustomerAction` | `title`, `note`, `due_date`, `done` | `clean_title` (`:70-74`): title is required after stripping whitespace. |
| `company_form` (`company_forms.py:5`) | `Company` | `name`, `email`, `phone`, `tax_code`, `commercial_registration`, `terms`, `street`, `building`, `area`, `post_code`, `add_no`, `country`, `city`, `short_address`, `website`, `logo`, `is_active` | `clean_email` (`:63-68`): rejects an email already used by another company. The comparison is an exact match and excludes the current instance. |
| `quote_form` (`quote_forms.py:5`) | `Quote` | `company_profile`, `customer_profile`, `tax_profile`, `tax_rate` | `__init__` (`:24-32`): `tax_profile` is limited to `is_active=True` (empty label "Select Tax Profile (Optional)"). `company_profile` is limited to `is_active=True` and is optional. `customer_profile` allows all customers. There is no `clean()`. The `tax_rate` bounds exist only as HTML attributes (`min=0`, `max=1`, `step=0.0001`). |
| `quote_item_form` (`quote_forms.py:35`) | `QuoteItem` | `product`, `unit_price`, `quantity`, `total_price` | `__init__` (`:40-42`): `product` queryset is all products. There is no `clean()`. `cost_price` is not in the form. The form is unused: the quote service validates through `backend/services/_quote_input.py` and sets the snapshot itself (`:112-116`). |

Form-level notes:
- The `product_form` model-level rules run again during ModelForm validation, because `Product.clean()` is called by `full_clean()`. The form and model checks agree.
- `quote_form` does not validate the tax rate range on the server. See section 12.
- Several widgets use `required: True` only as HTML attributes. There is no server-side difference.

---

## 6. Services

The ten business modules in `backend/services/` expose 64 operations under `SERVICE_API_VERSION = 1`. Each module lists its public functions in `__all__`. Callers pass plain data and keyword filters. Services validate, apply business rules and own write transactions. They return models, pages or structured results and raise typed errors from `services/errors.py`.

The HTTP views and future agent tools can share these operations and format results using `backend/payloads/`. Services depend on models and forms. Legacy import and its Tkinter UI have their own entry points.

### 6.1 `backend/services/legacy_import.py`

Engine that copies business data from the old QuoteX 0.2 SQLite database into the active database. It is shared by the `import_legacy` command (section 8) and the Tkinter UI (section 6.2), so both report the same numbers.

**Read-only guarantee.** The old database is opened with the SQLite URI `file:...?mode=ro` (`:179-187`). The module never writes to it. Only the active database is written.

**Exceptions.**
- `LegacyImportError(Exception)` (`:35-36`): raised for an unknown mode (`:266`) or a missing old database (`:182`, `:270`).
- `RefusedImport(Exception)` (`:39-44`): defined but never raised anywhere in the repo.

**Module constants.**

| Constant (line) | Purpose |
|---|---|
| `CLEAR_TABLES` (`:52-59`) | Tables deleted in Replace mode, in reverse-FK order: `backend_invoiceitem`, `backend_invoice`, `backend_deliverynoteitem`, `backend_deliverynote`, `backend_salesorderitem`, `backend_salesorder`, `backend_quoteitem`, `backend_quote`, `backend_documentcounter`, `backend_product`, `backend_coustomer`, `backend_company`, `backend_tax`. `auth_user` and `backend_useraisettings` are kept. `backend_customeraction` is not in the list (see section 12). |
| `SEQUENCE_RESET_TABLES` (`:61`) | Same list as `CLEAR_TABLES`. `sqlite_sequence` is reset for each one. |
| `COUNT_TABLES` (`:65-69`) | Old-database tables counted for the report. Includes `backend_userpreferences`, which is reported as dropped. |
| `RECON_TABLES` (`:72-75`) | The six tables used for the "has data" check and for reconciliation: company, tax, product, coustomer, quote, quoteitem. |
| `TABLES` (`:81-127`) | Import specs in dependency order (table below). |
| `INTEGRITY_CHECKS` (`:130-146`) | Five SQL orphan counts that run against the old database. |

**Import specs (`TABLES`).**

| New table | Columns copied from old | Extra handling |
|---|---|---|
| `backend_company` | 20 columns, including `logo` (path) and `terms` | None. The media file is not copied (see section 12). |
| `backend_tax` | `id, name, rate, description, is_active, created_at, updated_at` | None. |
| `backend_product` | `id, name, description, manfacturer, model_number, cost_price, selling_price, product_type` | None. |
| `backend_coustomer` | `id, name, phone` | None. |
| `backend_quote` | `id, created_at, quote_date, customer_profile_id, tax_rate, tax_profile_id, company_profile_id` | Adds `status = 'active'` for every row (`:118`). |
| `backend_quoteitem` | `id, unit_price, quantity, total_price, product_id, quote_id` | `cost_price` is taken from the old `backend_product.cost_price` at import time (`_cost_map`, `:230-234`). If the product is missing, it is set to 0 and the row is reported as skipped. |

**Functions.**

| Function (line) | Signature | Returns / side effects |
|---|---|---|
| `legacy_default_db` (`:152-173`) | `() -> Path \| None` | First existing file from: the `QUOTEX_LEGACY_DB` env var; `BASE_DIR/QuoteX_0.2/QuoteX/db.sqlite3`; `~/Desktop/QuoteX_0.2/QuoteX/db.sqlite3`; `~/QuoteX_0.2/QuoteX/db.sqlite3`. Returns `None` if none exists. No side effects. |
| `_open_old` (`:179-187`) | `(path) -> sqlite3.Connection` | Opens the old database read-only with `row_factory = sqlite3.Row`. Raises `LegacyImportError` if the file is missing. |
| `_q` (`:190-191`) | `(con, sql) -> int` | Runs a scalar query. |
| `_old_counts` (`:194-201`) | `(con) -> dict[str, int \| None]` | Counts each `COUNT_TABLES` entry. Tables that are missing in the old database get `None`. |
| `_integrity` (`:204-209`) | `(con) -> list[dict]` | Runs `INTEGRITY_CHECKS`. Each entry is `{label, orphans, ok}`. |
| `_new_business_counts` (`:212-222`) | `(cur) -> dict[str, int]` | Counts `RECON_TABLES` in the active database. Missing tables count as 0. |
| `_has_business_data` (`:225-227`) | `(cur) -> bool` | Unused. |
| `_cost_map` (`:230-234`) | `(con) -> dict[int, Any]` | Maps old product id to its `cost_price`. |
| `preview` (`:240-247`) | `(old_db) -> dict` | Calls `run_import(mode="refuse", dry_run=True)`. Not called from the repo. The UI and command call `run_import` directly. |
| `run_import` (`:250-405`) | `(old_db, mode="refuse", dry_run=False) -> dict` | The main transfer. See the flow below. |

**`run_import` flow.**
1. Validates `mode` (`"refuse"` or `"replace"`) and that the old file exists (`:265-270`).
2. Opens the old database read-only and builds the result skeleton (`:272-287`).
3. Reads old counts and runs integrity checks (`:290-292`).
4. Reads active-database counts and sets `new_has_business_data` (`:294-298`).
5. **Refuse.** If mode is `refuse`, the active database has business data, and this is not a dry run, it returns with `refused=True` and an error message. Nothing is written (`:301-308`).
6. Reads `cost_map` (`:310`).
7. **Dry run.** Returns the per-table read counts and an `actions` block (`would_clear`, `would_refuse`). Nothing is written (`:312-325`).
8. **Integrity guard.** If any orphan check failed, returns with an error and nothing is written (`:327-333`).
9. Opens `transaction.atomic()` (`:337`). In Replace mode it deletes `CLEAR_TABLES` and their `sqlite_sequence` rows (`:338-342`). Then, for each `TABLES` spec, it reads the old rows, builds tuples (adding the cost snapshot or the constant `status`), and `executemany`-inserts them into the new table (`:344-382`). Finally it resets `sqlite_sequence` for each `SEQUENCE_RESET_TABLES` entry to `MAX(id)` (`:385-391`).
10. Runs reconciliation after the transaction commits. For each `RECON_TABLES` entry it compares old and new counts (`:394-400`). `ok` is `True` only if every table matches (`:402`).
11. `finally` closes the old connection (`:404-405`).

**Result dict** (returned by `run_import`):

| Key | Meaning |
|---|---|
| `old_db`, `mode`, `dry_run` | Inputs echoed back. |
| `old_counts` | `{table: count or None}` for `COUNT_TABLES`. |
| `integrity` | List of `{label, orphans, ok}`. |
| `integrity_ok` | `True` when all integrity checks pass. |
| `new_has_business_data` | `True` when any `RECON_TABLES` count is greater than 0. |
| `imported` | One row per `TABLES` entry: `table`, `read`, `written`, `skipped`, `skipped_reasons` (`[{id, reason}]`). In dry-run mode only `table` and `read` are meaningful. |
| `reconciliation` | One row per `RECON_TABLES` entry: `table`, `old`, `new`, `ok`. Empty for refuse, dry-run and integrity-failure results. |
| `dropped` | Always `["backend_userpreferences"]`. |
| `refused` | `True` only for a refused import. |
| `ok` | `True` only when every reconciliation row matches. |
| `error` | Message string, or `None`. Set for refusal and integrity failure. |
| `actions` | Dry run only: `would_clear`, `would_refuse`. |

**Side effects.** Writes only to the active database, and only inside one `transaction.atomic()` block. Reads from the old database only.

**Errors that are not caught.** Database errors inside `run_import` (for example, a foreign-key failure on commit) propagate to the caller. See section 12.

### 6.2 `backend/services/legacy_transfer_app.py`

Desktop Tkinter window for the legacy transfer. It replaced an earlier React page and REST endpoints. It is launched by `launcher.py` (`launcher.py:548`, the `legacy-transfer` command), and can also run directly with `python -m backend.services.legacy_transfer_app`.

| Symbol (line) | Purpose |
|---|---|
| `DEFAULT_OLD_DB` (`:37`) | Relative fallback path: `QuoteX_0.2/QuoteX/db.sqlite3`. |
| `_TABLE_LABELS` (`:45-53`) | Maps table names to display labels, for example `coustomer` to "Customers". |
| `_table_label(table)` (`:56-58`) | Strips the `backend_` prefix and looks up the label. |
| `_format_report(d)` (`:64-136`) | Turns a `run_import` result into `[(text, tag)]` lines for the report pane. Tags are `heading`, `ok`, `warn` or `error`. The refusal branch returns early (`:94-99`). The "userpreferences dropped" line is hard-coded (`:126`). |
| `LegacyTransferApp` (`:142`) | The window. `_build_ui` (`:156`) builds the source path, mode radio buttons (`refuse` or `replace`), Preview and Import buttons, and a report text box. `_defaults` (`:227-237`) pre-fills the path from `legacy_default_db()`. |
| `_on_preview` (`:290-311`) | Runs a dry run in a worker thread and renders the result. |
| `_on_import` (`:314-352`) | In Replace mode, a cached preview that showed business data leads straight to the confirmation dialog and then the import. Otherwise a fresh dry run runs first, and the confirmation is asked only if that run shows data. The cache is not tied to the source path. Refuse mode goes straight to the import. |
| `_confirm_replace` (`:354-365`) | Yes/no dialog that warns that business data will be deleted. |
| `_start_import` (`:367-397`) | Runs the real import in a worker thread and shows the success, refusal or mismatch dialog. |
| `_run_worker` (`:271-283`) | Runs a function on a daemon thread, catches any `Exception`, and returns `(ok, payload)` to the UI thread through `root.after`. |
| `_browse_db` (`:240-246`), `_paths` (`:249-261`), `_set_busy` (`:263-268`), `_worker_done` (`:285-287`) | File picker; checks that a path is set and is an existing file (otherwise shows a message box); disables the buttons and sets the wait cursor while a worker runs; re-enables them and calls the callback on the UI thread. |
| `_render` (`:400-405`) | Writes the formatted report into the text widget. |
| `main()` (`:408-423`) | Calls `django.setup()` with `main.settings` if settings are not configured, creates the Tk root, applies the Vista theme on Windows, and runs `mainloop()`. |

Side effects: writes only through `legacy_import.run_import`. It never touches the old folder.

---

## 7. Other non-view modules

### 7.1 `backend/ai_crypto.py`

Fernet helpers for `UserAISettings.encrypted_api_key`. Used by `api_ai_settings_views.py:11` and `api_product_import_views.py:7`.

| Function (line) | Signature | Behaviour |
|---|---|---|
| `_fernet_key` (`:9-19`) | `() -> bytes` | Key source, in order: `settings.AI_ENCRYPTION_KEY` (bytes returned as-is, strings encoded as ASCII). If the setting is empty and `DEBUG` is on, derives a key from `SECRET_KEY` with SHA-256 and URL-safe base64 (`:16-18`). If the setting is empty and `DEBUG` is off, raises `ImproperlyConfigured` (`:19`). `AI_ENCRYPTION_KEY` comes from the environment (`main/settings.py:225`). |
| `encrypt_secret` (`:22-25`) | `(plain: str) -> str` | Returns `""` for empty input. Otherwise returns the Fernet token as an ASCII string. Does not catch errors. |
| `decrypt_secret` (`:28-34`) | `(token: str) -> str` | Returns `""` for empty input. Returns `""` on `InvalidToken` or `ValueError`. |
| `api_key_hint` (`:37-42`) | `(plain: str) -> str` | `""` for empty input, `"****"` for 4 or fewer characters, otherwise `"...XXXX"` (last four characters). |

### 7.2 `backend/vlm_extract.py`

AI-based product extraction from document images. Used by `api_product_import_views.py:10`. This module does not write to the database.

| Symbol (line) | Purpose |
|---|---|
| `ExtractedProduct` (`:4-17`) | Pydantic model with `name` (required), `description`, `product_type`, `manufacturer`, `model_number`, `detected_price` (text, not parsed) and `source`. All except `name` default to `""`. The field is `manufacturer`, not `manfacturer`. |
| `ExtractionResult` (`:20-21`) | `products: list[ExtractedProduct]`. |
| `EXTRACTION_SYSTEM` (`:24-31`) | System prompt. It says to extract only visible values and to treat document text as untrusted data. |
| `extract_products_from_images` (`:34-85`) | Keyword-only arguments: `images` (a list of `(mime, bytes)`), `base_url`, `model_id`, `api_key`. Builds a `ChatOpenAI` client with `temperature=0`, calls `with_structured_output(ExtractionResult)`, sends each image as a `data:` URL, and returns the product list. Handles `None`, `ExtractionResult`, dict and object results. |

The view maps `manufacturer` to `Product.manfacturer` (`api_product_import_views.py:185-197`).

### 7.3 `backend/apps.py`

`BackendConfig` (`:4-6`): `name = 'backend'` and `default_auto_field = 'django.db.models.BigAutoField'`. There is no `ready()` method, so no signal handlers are connected.

---

## 8. Management commands

Both commands live in `backend/management/commands/`. `commands/__init__.py` is empty. `management/__init__.py` contains only a comment.

### 8.1 `populate_data`

File: `backend/management/commands/populate_data.py`. Help text: "Populate the database with sample data for development".

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `--clear` | flag | off | Deletes existing quotes, quote items, products, customers, tax profiles and companies first (`:72-80`). |
| `--companies` | int | 5 | Companies to create. The first 5 are fixed sample records. Extra ones get random names (`:173-199`). |
| `--customers` | int | 25 | Random customers (`:222-258`). |
| `--products` | int | 50 | Random products across four categories (`:260-321`). |
| `--quotes` | int | 30 | Quotes with 1 to 5 items each (`:323-370`). |

Steps (`handle`, `:44-70`):
1. If `--clear`, run `clear_data`.
2. Create superuser `admin` / `admin123` if no user named `admin` exists (`:82-90`).
3. Create companies, the six fixed tax profiles (one inactive, `:203-220`), customers, products and quotes.
4. Print counts.

Quotes get a random tax profile 90% of the time (`:333`). Their `tax_rate` is `0.10` when there is no profile and `0.00` when there is one (`:340`). About 30% of items use a discounted unit price (`:350-353`).

Example:

```
python manage.py populate_data --companies 8 --customers 40 --products 100 --quotes 60
python manage.py populate_data --clear
```

Note: `--clear` fails once any sales order, delivery note or invoice exists, because those reference the quotes, products and customers it deletes. See section 12.

### 8.2 `import_legacy`

File: `backend/management/commands/import_legacy.py`. Help text: "Import business data from the old QuoteX 0.2 DB into the active DB. Old DB is opened READ-ONLY (?mode=ro) and is never modified."

| Argument | Meaning |
|---|---|
| `--old-db PATH` | Path to the old SQLite file. Default: `legacy_default_db()` (section 6.1), or `BASE_DIR/QuoteX_0.2/QuoteX/db.sqlite3` when none is found (`:33-41`). |
| `--dry-run` | Reads the old database and prints the report. Writes nothing. |
| `--replace` | Clears the active business tables first, then imports. Keeps `auth_user` and AI settings. |
| `--no-clear` | Documented as a "deprecated safe alias". It only conflicts with `--replace` (`:77-78`). Otherwise it does nothing, because refuse is already the default. |

Behaviour:
- Default mode is `refuse`. The import stops if the active database already has business data (`:80`).
- Output has four sections: old counts, integrity results, the active database state and the reconciliation table. The active-state section prints only the business-data flag, not per-table counts, because `_print` reads a `new_counts` key that `run_import` never returns (section 12, item 10). A dry run prints "DRY RUN — nothing written" (`:98-159`).
- Exit code is 1 when `LegacyImportError` is raised (`:90-92`), and also when the result has an `error` that is not a refusal (`:157-159`). A refusal exits 0 (see section 12).

Examples:

```
python manage.py import_legacy --dry-run
python manage.py import_legacy
python manage.py import_legacy --replace --old-db "C:\path\to\QuoteX_0.2\QuoteX\db.sqlite3"
```

The environment variable `QUOTEX_LEGACY_DB` overrides the default path.

---

## 9. Admin

File: `backend/admin.py`. Every registration below is a `ModelAdmin` unless noted.

| Model | Admin class (line) | `list_display` | `list_filter` | `search_fields` | `readonly_fields` | Inlines |
|---|---|---|---|---|---|---|
| `Company` | `CompanyAdmin` (`:22-27`) | name, email, phone, city, is_active, created_at | is_active, created_at, city | name, email, phone, city | created_at, updated_at | none |
| `Product` | `ProductAdmin` (`:30-39`) | name, model_number, manfacturer, cost_price, selling_price | none | name, model_number, manfacturer | none | none |
| `Coustomer` | `CustomerAdmin` (`:42-45`) | name, phone | none | name, phone | none | none |
| `CustomerAction` | `CustomerActionAdmin` (`:53-59`) | title, customer, done, due_date, created_at | done | title, customer__name, note | created_at, updated_at | none (has `autocomplete_fields = ("customer",)`) |
| `Tax` | `TaxAdmin` (`:62-65`) | name, rate, is_active | is_active | none | none | none |
| `Quote` | `QuoteAdmin` (`:73-78`) | id, customer_profile, quote_date, status, created_at | created_at | customer_profile__name | none | `QuoteItemInline` (extra 0) |
| `SalesOrder` | `SalesOrderAdmin` (`:91-106`) | order_number, customer_profile, status, created_at | status, created_at | order_number, customer_profile__name | order_number, quote, company_profile, customer_profile, tax_profile, tax_rate, created_at | `SalesOrderItemInline` (read-only, no add or delete) |
| `DeliveryNote` | `DeliveryNoteAdmin` (`:119-125`) | delivery_number, sales_order, status, delivery_date | status, created_at | delivery_number, sales_order__order_number | delivery_number, sales_order, created_at | `DeliveryNoteItemInline` (read-only, no add or delete) |
| `Invoice` | `InvoiceAdmin` (`:138-153`) | invoice_number, sales_order, status, paid_at | status, created_at | invoice_number, sales_order__order_number, customer_profile__name | invoice_number, sales_order, delivery_note, company_profile, customer_profile, tax_profile, tax_rate, created_at | `InvoiceItemInline` (read-only, no add or delete) |
| `UserAISettings` | `UserAISettingsAdmin` (`:156-160`) | user, base_url, model_id, updated_at | none | user__username, model_id | encrypted_api_key, created_at, updated_at | none |
| `PrintPreset` | `PrintPresetAdmin` (`:163-168`) | id, document_type, owner, config_version, updated_at | document_type | owner__username | created_at, updated_at, config_version | none |

Notes:
- `SalesOrderAdmin` is a "price lock" (comment at `:96`). Only `status` stays editable. Its inline rows are read-only and cannot be added or deleted.
- `DeliveryNoteAdmin` and `InvoiceAdmin` leave `quote` editable (`:124`, `:143-152`), while `sales_order` is read-only.
- `UserAISettingsAdmin` makes the encrypted token read-only. It is still shown on the change form, but it cannot be edited there. The plaintext key is never stored.
- Not registered as standalone admins: `QuoteItem`, `SalesOrderItem`, `DeliveryNoteItem`, `InvoiceItem` (inline only) and `DocumentCounter`.
- `CustomerActionInline` (`:48-50`) is defined but not used.

---

## 10. Migration history

There are 42 migration files, numbered `0001` to `0041`. Two files share the number `0004`. Migration `0005_merge_20250620_1737` merges two `0004` leaves. The current state matches `models.py`, as shown by `makemigrations --check`. Headers were generated by Django 5.2.3 for most files and by 6.0.4 for `0028`, `0029`, `0032` and `0036`.

| Migrations | Schema change |
|---|---|
| 0001 to 0002 | `Product` created with `price` and `stock`. `stock` removed. |
| 0003 to 0006 | `Quote` and `QuoteItem` created. Quote customer fields reshaped. `0004_remove_quote_quote_date` removed `quote_date`, and 0006 added it back. `created_at` added. 0005 is the merge node. |
| 0004 (`alter_quote_customer_email`) | Despite its name, this renames `customer_email` to `customer_address` and sets it to `CharField(255)`. |
| 0007 | `Coustomer` model introduced with email and address. Quote `customer_name` and `customer_address` removed. `Quote.customer_profile` FK added with CASCADE. |
| 0008 | `Quote.tax_rate` added. |
| 0009 | Coustomer gets address-style fields (`add_no`, `area`, `building`, `city`, `commercial_registration`, `country`, `post_code`, `short_address`, `street`, `tax_code`). Address removed. `customer_code` added. |
| 0010 to 0014 | `customer_code` altered several times, with UUID defaults in 0011 to 0013, then removed in 0014. |
| 0015 | `Tax` model. |
| 0016 | `Quote.tax_profile` FK, SET_NULL. |
| 0017 to 0018 | `Company` model. `Quote.company_profile` FK added with `default=1`, so existing quotes pointed at Company id 1. 0018 made it nullable. |
| 0019 to 0022 | `Product.cost_price` and `selling_price` added. `price` made nullable (0019), then removed (0020). Defaults removed and help text added (0022). |
| 0021, 0025 to 0027, 0029 | `UserPreferences` created, reshaped and deleted. 0029 deletes the model. Its data is not imported (reported as dropped). |
| 0023 | `Company.terms` added. |
| 0024 | Coustomer trimmed to `name` and `phone`. |
| 0028 | `Quote.customer_profile`, `Quote.company_profile` and `QuoteItem.product` changed from CASCADE to PROTECT. |
| 0030 | `UserAISettings` created. |
| 0031 | `QuoteItem.cost_price` added. A RunPython step backfills it from `Product.cost_price`. Reverse is a no-op. |
| 0032 | `Product.description`, `manfacturer`, `model_number` and `product_type` made blank-able with default `""`. |
| 0033 | `Quote.status` added. `DocumentCounter`, `SalesOrder` and `SalesOrderItem` created. |
| 0034 | `DeliveryNote` and `DeliveryNoteItem` created. |
| 0035 | `Invoice` and `InvoiceItem` created. |
| 0036 | `PrintPreset` and `PrintPresetSelection` created. Unique constraint on (owner, document_type, name). |
| 0037 | RunPython keeps one preset per (owner, document type), preferring the active one, else the earliest. Removes the name field, the `PrintPresetSelection` model and the old constraint. Adds unique (owner, document_type). |
| 0038 | `PrintPreset` ordering changed to `document_type, id`. |
| 0039 | `DeliveryNote.quote` and `Invoice.quote` added (direct "free chain"). `DeliveryNote.sales_order` and `Invoice.sales_order` made nullable. |
| 0040 | `CustomerAction` created. |
| 0041 | Quote, SalesOrder and Invoice tax rate defaults use `Decimal("0.00")`. Existing values are preserved. |

---

## 11. Business rules and invariants

These are the rules the code enforces, or depends on, as read from the source.

1. **Price validity.** `Product` requires `cost_price > 0`, `selling_price > 0` and `selling_price >= cost_price`. The rule is enforced on every `save()` (`models.py:95-114`) and again in `product_form.clean` (`product_forms.py:43-60`).
2. **Cost snapshots.** Cost is copied onto each line when a document is created. `QuoteItem.cost_price` is set from the product cost when the request does not supply one (`backend/services/_quote_input.py:112-116`). Sales-order and invoice lines copy `cost_price` and `total_price` from the source line (`backend/services/sales_orders.py:67-69`, `backend/services/invoices.py:131-133`). Later product cost changes do not affect existing lines.
3. **Frozen versus live tax.** A quote's totals follow its tax profile while the profile is active; otherwise they use the manual `tax_rate`. Sales-order and invoice totals use the frozen `tax_rate` and never re-read the profile.
4. **Quote to sales order is one-to-one.** `SalesOrder.quote` is a OneToOneField with PROTECT. A quote has at most one sales order.
5. **Sales order to invoice is one-to-one.** `Invoice.sales_order` is unique and nullable. A sales order has at most one invoice.
6. **Direct chains are not unique.** `DeliveryNote.quote` and `Invoice.quote` are plain FKs, so a quote can have several direct invoices or delivery notes. Nothing checks that `quote` matches `sales_order.quote`.
7. **Document numbering.** Numbers have the form `{SO|DN|INV}-{UTC year}-{seq:04d}`. The sequence is per type and per year (`DocumentCounter`, `models.py:278-286`). Numbers are unique per model. Replace-mode legacy import clears the counters (`legacy_import.py:57`).
8. **Protected deletion.** `PROTECT` applies to: a quote referenced by a sales order, delivery note or invoice; a customer, company or product referenced by any document; and a sales order referenced by a delivery note or invoice. `SET_NULL` applies to tax profile references. `CASCADE` applies to line items, customer actions, AI settings and print presets.
9. **Status enumerations.** `Quote` uses active or accepted. `SalesOrder` uses confirmed or fulfilled. `DeliveryNote` uses pending or delivered. `Invoice` uses unpaid or paid. The models do not restrict transitions. The views' transition logic was not checked.
10. **One print preset per owner and document type.** Enforced by a unique constraint (`models.py:532-539`). Absence of a row means the factory default applies (comment at `models.py:518-520`).
11. **AI key at rest.** The API key is stored only as a Fernet token (`UserAISettings.encrypted_api_key`). The admin shows it read-only.
12. **Legacy import invariants.** The old database is opened read-only. Replace mode keeps the admin login and AI settings. Refuse is the default and does nothing when business data exists. Integrity failures block the import. The result is reconciled by row count per table.
13. **Sales-order admin price lock.** Sales-order items and invoice items cannot be added or deleted in admin, and their fields are read-only (`admin.py:81-89`, `:128-135`).

---

## 12. Notes and gotchas

Items marked **[verified]** were reproduced against scratch copies of `db.sqlite3`. Items marked **[reading]** come from code reading only.

### Bugs

1. **[verified] Replace-mode legacy import keeps customer actions.** `backend_customeraction` is not in `CLEAR_TABLES` (`legacy_import.py:52-59`), but the UI text says Replace clears all business data (`legacy_transfer_app.py:357-362`). Results:
   - With an action on a customer that also exists in the legacy data, the import succeeded and the action row survived.
   - With an action on a customer that is not in the legacy data, the import failed with `IntegrityError: FOREIGN KEY constraint failed` at commit. The transaction rolled back, so nothing was lost. The command does not catch this error (it only catches `LegacyImportError`, `import_legacy.py:90`). The UI reports it as "Import failed".
   - The foreign keys are `DEFERRABLE INITIALLY DEFERRED` (checked in the table DDL), so the failure happens at COMMIT. Re-run in review on scratch copies: the same-customer case succeeded with the action kept, and the missing-customer case raised `IntegrityError` at commit, rolled back, and exited 1.
   - Fix: add `backend_customeraction` to `CLEAR_TABLES` and to the delete order before `backend_coustomer`.

2. **[verified] `populate_data --clear` fails once sales documents exist.** `clear_data` (`populate_data.py:72-80`) deletes quotes, products, customers, companies and tax profiles. It does not cover sales orders, delivery notes, invoices or their items. A `Quote` referenced by a `SalesOrder`, `DeliveryNote` or `Invoice` raises `ProtectedError`. Re-run in review on a scratch copy: the error names `SalesOrder.quote` and `DeliveryNote.quote`, every quote item had already been deleted, and all 71 quotes remained. The command has no `transaction.atomic()`, so rows deleted before the failure stay deleted. The real database has one sales order and two delivery notes, so this would fail on it.

3. **[reading] Seeded quote items have zero cost.** `create_quotes` does not pass `cost_price` (`populate_data.py:357-363`), so the field defaults to 0. Seeded data therefore shows profit equal to revenue.

4. **[reading] Other seed command issues.**
   - Extra company emails are missing a dot before `example.com` (`populate_data.py:191`). Example: `info@smartlogisticscorp1example.com`.
   - `--quotes N` with `--companies 0` or `--customers 0` raises `IndexError` from `random.choice` on an empty list (`:331-332`).
   - Unit and total prices are not quantized before saving (`:351-355`). `total_price` is computed from the unquantized unit price. On SQLite the unrounded values are stored, and Django rounds them to 2 places on read, so the displayed `unit_price * quantity` can differ from `total_price` by a few cents. In a 200-item test seed, 34 items differed, by at most 0.04 (verified). See item 11.
   - Quotes that get the inactive "Old VAT Rate" profile are saved with `tax_rate = 0.00` (`:340`), so they show no tax.
   - It creates an admin superuser with password `admin123` if one is missing (`:84-89`). That is acceptable for development, but dangerous if the command is run elsewhere.

5. **[reading] A refused import exits with code 0.** `_print` returns early on refusal (`import_legacy.py:118-123`), and the `error` check that calls `SystemExit(1)` is never reached (`:157-159`). Scripts that rely on the exit code will treat a refusal as success. Re-run in review: exit code 0 confirmed.

6. Quote, sales order and invoice defaults use `Decimal("0.00")` (F13), so new instances can multiply decimal subtotals by their manual rate.

7. **[reading] `ai_crypto.decrypt_secret` hides configuration errors.** It catches `ValueError` as well as `InvalidToken` (`ai_crypto.py:33`). A malformed `AI_ENCRYPTION_KEY` makes `Fernet(...)` raise `ValueError` (verified: "Fernet key must be 32 url-safe base64-encoded bytes"). The same silent `""` result happens when the key is wrong, or when `SECRET_KEY` changes in DEBUG (the fallback key is derived from it, `:16-18`). `encrypt_secret` does not catch the error, so saving fails loudly while reading fails silently.

8. **[reading] Legacy import data gaps.**
   - Imported quotes all get `status = 'active'` (`legacy_import.py:118`). The legacy schema had no status field.
   - Imported quote items get the legacy product's current `cost_price`, not a cost at quote time (`:354-362`).
   - `Company.logo` paths are copied (`:84-86`), but media files are not (`legacy_import.py:19-20`). Imported companies can point at logo files that do not exist.

9. **[reading] Refuse check covers only six tables.** `_new_business_counts` counts only `RECON_TABLES` (`legacy_import.py:72-75`, `:212-222`). It does not count sales orders, delivery notes, invoices, customer actions or document counters. Sales orders and customer actions depend on counted rows, but `DocumentCounter` has no link to anything, and delivery notes and invoices can exist with neither a quote nor a sales order (item 16). A database holding only such rows passes the check, and the import then runs with those rows left in place.

10. **[verified] `import_legacy` never prints per-table new counts.** `_print` reads `d.get("new_counts", {})` (`import_legacy.py:110`), but `run_import` never sets that key (its result skeleton is `legacy_import.py:273-287`). The "New DB state" block therefore prints only the "already has business data" line. Re-run in review: a dry run against a populated database printed the header and the flag, with no table rows.
11. The quote service rounds unit prices, costs and totals before saving (F4). SQLite can still store extra precision from older rows or other writers, including the development seed command.

### Inconsistencies

12. **[reading] Tax-rate bounds are not enforced by the model.** `Tax.rate` and the `tax_rate` fields on quote, sales order and invoice have no validators. The 0 to 1 limit exists only in `tax_form.clean_rate` (`tax_forms.py:34-40`) and as HTML attributes on `quote_form` (`quote_forms.py:13-21`) and `tax_form` (`tax_forms.py:19-20`). The Django admin (a plain ModelAdmin) accepts negative values and values up to 9.9999. `Tax.rate` is labelled "Tax Rate (%)" but stores fractions. `Tax.__str__` shows Decimal scale artifacts such as `8.7500%`.

13. **[reading] `quote_form` rejects a quote whose profile was deactivated.** `tax_profile` and `company_profile` querysets are filtered to active rows (`quote_forms.py:27-29`). Re-submitting a quote that references a since-deactivated profile or company fails as an invalid choice.

14. **[reading] Profile changes reach quotes differently from sales orders and invoices.** `Quote.tax_amount()` uses the profile's live rate while the profile is active (`models.py:166-167`). It uses the stored `tax_rate` when the profile is inactive or has been deleted (`SET_NULL`). That stored value is copied from the profile when the quote is created or updated (`backend/services/_quote_input.py:38`, stored by `_set_quote_fields` in `backend/services/quotes.py:67-72`) and is not refreshed when the profile changes. So deactivating or deleting a profile changes a quote's total only if the stored rate differs from the profile's rate. Editing a profile's rate changes open quote totals at once, but a sales order or invoice keeps the rate copied at conversion (`backend/services/sales_orders.py:94`, `backend/services/invoices.py:110`), so the documents can disagree. Sales-order and invoice `get_tax_display_name()` ignore `is_active` (`:342-343`, `:484`), but their totals are frozen, so they do not change.

15. **[reading] Totals are not enforced.** The model does not tie `total_price` to `unit_price * quantity`. The quote service computes it (`backend/services/_quote_input.py:122`), but `quote_item_form` accepts `total_price` as a free field (`quote_forms.py:38`). `quantity` allows 0 in the model, form and admin (`PositiveIntegerField`). The quote service rejects it (`backend/services/_quote_input.py:138-151`).

16. **[reading] Document links are not constrained.** `DeliveryNote` and `Invoice` can have neither a sales order nor a quote, and no `CheckConstraint` or `clean()` checks that `quote` matches `sales_order.quote`. An invoice can be linked to a quote and a sales order that belong to different quotes.

17. **[reading] Company email uniqueness is form-only.** The only check is `company_form.clean_email` (`company_forms.py:63-68`). There is no model constraint, and the comparison is case-sensitive. The admin does not use `company_form`, so it can create duplicates.

18. **[reading] Admin bypasses preset validation.** `PrintPresetAdmin` exposes `config` as editable JSON (`admin.py:163-168`). Schema validation (`validate_or_raise`) runs in the print template service (`backend/services/print_templates.py:58`), not in the model.

19. **[reading] Admin is looser than the price lock suggests.** `DeliveryNote.quote` is editable (`admin.py:124`), and so are `Invoice.quote`, `status`, `paid_at` and the payment fields. Nothing in the models restricts status transitions. `QuoteItemInline` (`admin.py:68-70`) has no field restrictions, so the `cost_price` snapshot on a quote line can be edited in admin.

20. **[reading] Naming debt.** `Coustomer` is misspelled throughout, including the table name and the form and admin names. `manfacturer` is misspelled in the DB column, form, admin, seed command and legacy import. The AI schema uses `manufacturer`, and the view maps between them (`api_product_import_views.py:185-197`). Renaming either would need a migration.

21. **[reading] CustomerAction ordering depends on NULL handling.** `ordering = ["done", "due_date", "-created_at"]` relies on the database's NULL sort order. On SQLite, which is the configured database, NULL sorts first in ascending order, so undated open actions appear above dated ones.

22. **[reading] `Product.save()` raises `ValidationError` directly.** Code that saves products outside a form must catch it. `QuerySet.update()` bypasses the check.

23. **[verified] `DocumentCounter` relies on callers.** `next_number()` must run inside `transaction.atomic()` (`models.py:280`). All five current call sites do (section 3.8), but nothing enforces it. The year is UTC because `timezone.now()` returns UTC when `USE_TZ` is on, so documents created near New Year in a local time zone can get the previous year's number.

24. **[reading] Minor.** `InvoiceItem` has no `__str__`, so admin and shell show `InvoiceItem object (n)`. `QuoteItem.__str__` says "Quote for {product}", which is misleading. `Company.get_full_address()` leaves out `add_no` and `short_address`, which may be intentional.

### Dead code and leftovers

25. `RefusedImport` (`legacy_import.py:39-44`), `_has_business_data` (`:225-227`), `legacy_import.preview()` (`:240-247`), `CustomerActionInline` (`admin.py:48-50`). None have callers.
26. `--no-clear` in `import_legacy` (`:67-72`) only conflicts with `--replace`. It is a no-op, labelled deprecated.
27. PyInstaller collects the service and payload packages through `collect_submodules("backend")`. The legacy transfer entry point remains an explicit hidden import.
28. `backend/forms/__init__.py` and `backend/froms.py` export the same forms. Only `froms.py` imports the package, and five views import `froms.py`. Removing `froms.py` means changing those five imports. The package re-export is needed only while the views depend on `froms.py`.
29. The migration file name `0004_alter_quote_customer_email` does not match what it does (section 10).
