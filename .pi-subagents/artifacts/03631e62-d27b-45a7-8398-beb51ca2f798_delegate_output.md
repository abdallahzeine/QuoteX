Implemented the backend Print Presets feature.

## API contract

All endpoints require authentication.

### List and create

`GET /api/print-presets/?document_type=<type>`

`document_type` is required and must be one of `quote`, `sales_order`, `delivery_note`, or `invoice`.

Response:

```json
{
  "document_type": "quote",
  "config_version": 1,
  "factory_default": {},
  "presets": [],
  "active_selection": {
    "preset_id": null,
    "preset": null,
    "is_factory": true
  }
}
```

When active, `active_selection.preset` is the complete preset payload.

`POST /api/print-presets/`

Request:

```json
{
  "document_type": "quote",
  "name": "My Quote Layout",
  "config": {}
}
```

`config` is optional. When omitted, a deep copy of the factory default is stored.

Response: HTTP 201 with:

```json
{
  "id": 1,
  "document_type": "quote",
  "name": "My Quote Layout",
  "config": {},
  "config_version": 1,
  "is_factory": false,
  "created_at": "2026-08-05T20:00:00+00:00",
  "updated_at": "2026-08-05T20:00:00+00:00"
}
```

### Detail

`GET /api/print-presets/<preset_id>/`

`PUT /api/print-presets/<preset_id>/`

`PATCH /api/print-presets/<preset_id>/`

Update request:

```json
{
  "name": "Updated Name",
  "config": {}
}
```

Both fields are optional for PATCH-style updates. Response is the complete preset payload.

`DELETE /api/print-presets/<preset_id>/`

Response: HTTP 204. Deleting the active preset automatically clears the selection through `SET_NULL`.

### Duplicate

`POST /api/print-presets/<preset_id>/duplicate/`

Request:

```json
{
  "name": "Optional Copy Name"
}
```

`name` is optional; default is `"<original name> (copy)"`.

Response: HTTP 201 with the complete new preset payload.

### Activate

`POST /api/print-presets/<preset_id>/activate/`

Request body may be `{}`.

Response:

```json
{
  "document_type": "quote",
  "active_selection": {
    "preset_id": 1,
    "preset": {},
    "is_factory": false
  }
}
```

### Use factory default

`POST /api/print-presets/use-default/`

Request:

```json
{
  "document_type": "quote"
}
```

Response:

```json
{
  "document_type": "quote",
  "active_selection": {
    "preset_id": null,
    "preset": null,
    "is_factory": true
  }
}
```

### Reset to factory

`POST /api/print-presets/reset-to-factory/`

Request and response shape are the same as `use-default`. This clears only the active selection and preserves all user presets.

### Factory configuration

`GET /api/print-presets/factory-default/?document_type=quote`

Returns the raw factory configuration object without a preset wrapper.

## Configuration schema

Top-level keys:

```json
{
  "version": 1,
  "document_type": "quote",
  "title": "QUOTE",
  "number_label": "Quote #",
  "sections": [],
  "fields": {},
  "item_columns": [],
  "custom_blocks": []
}
```

- `version`: currently `1`.
- `document_type`: `quote`, `sales_order`, `delivery_note`, or `invoice`.
- `title`: document heading, maximum 80 characters.
- `number_label`: document number prefix, maximum 80 characters.
- `sections`: ordered section objects containing `id`, `visible`, and optional `label`.
- `fields`: field configuration keyed by canonical field IDs, each with `visible` and `label`.
- `item_columns`: ordered list of all item columns, each with `id`, `visible`, and `label`.
- `custom_blocks`: up to 8 blocks with `id`, `placement`, `title`, `content`, and optional `order`.

Built-in sections include `header`, `customer`, `items`, `totals`, `payment_status`, `terms`, `signature`, and `footer`.

The built-in parent-document field is `doc.reference`. It is visible for sales orders, delivery notes, and invoices, and hidden for quotes.

HTML, JavaScript, CSS, event-handler attributes, `javascript:`, `url(...)`, and related markup are rejected during validation.

## Factory defaults

Implemented in:

- `backend/print_presets/defaults.py`
- `get_factory_default(document_type)`
- `get_factory_defaults()`

Defaults match the current frontend renderer:

- `quote`: `QUOTE`, `Quote #`, `Quote To:`, prices/totals visible, terms visible, reference/payment/signature hidden.
- `sales_order`: `SALES ORDER`, `Order `, `Sold To:`, quote reference visible, prices/totals visible, terms visible.
- `delivery_note`: `DELIVERY NOTE`, `Delivery `, `Deliver To:`, parent sales-order reference visible, price columns/totals/terms hidden, signature section visible.
- `invoice`: `INVOICE`, `Invoice `, `Bill To:`, sales-order/delivery reference visible, prices/totals/payment status/terms visible.

Terms continue to use the existing renderer behavior:

- Quote: company terms plus the 14-day validity message.
- Sales order: company terms when present.
- Delivery note: no terms.
- Invoice: company terms plus the 30-day payment message.

## Validation and migration checks

Passed:

- `python manage.py check`
- `python manage.py makemigrations backend --check`
- `python manage.py migrate`
- `python manage.py showmigrations backend` — `0036_print_preset_models` applied
- `python manage.py test backend.tests_print_presets` — **16 tests passed**
- `python manage.py test backend` — **71 tests passed**
- `python manage.py test` — **71 tests passed**

Manual verification for all four document types returned:

```json
{
  "keys": [
    "active_selection",
    "config_version",
    "document_type",
    "factory_default",
    "presets"
  ],
  "presets": 0,
  "active_selection": {
    "preset_id": null,
    "preset": null,
    "is_factory": true
  },
  "factory_keys": [
    "custom_blocks",
    "document_type",
    "fields",
    "item_columns",
    "number_label",
    "sections",
    "title",
    "version"
  ]
}
```

## Files created or modified

- `backend/models.py`
- `backend/admin.py`
- `backend/urls.py`
- `backend/migrations/0036_print_preset_models.py`
- `backend/print_presets/__init__.py`
- `backend/print_presets/schema.py`
- `backend/print_presets/defaults.py`
- `backend/print_presets/validation.py`
- `backend/views/api_print_preset_views.py`
- `backend/tests_print_presets.py`