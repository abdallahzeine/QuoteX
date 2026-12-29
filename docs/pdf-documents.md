# PDF documents

QuoteX produces real PDF files for quotes and delivery notes, and each of the
two document types has one template the user can customize.

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Components | [pdfcn](https://github.com/shadcn-labs/pdfcn), Takumi base, commit `b91cd4b` (MIT), copied into `frontend/src/components/pdf/` | pdfcn is copy-and-own, not an npm package |
| Engine | `takumi-pdf` 0.23.1 (WebAssembly), in a Web Worker in the browser | Works offline in the exe. Vector text, tagged PDF. Arabic shaping, bidi, repeating `<thead>` and page counters |
| Fonts | Bundled through `@fontsource/*`; never fetched from a CDN | The app runs offline; Takumi does not read system fonts |
| Preview | The same PDF bytes drawn with `pdfjs-dist` | Preview and file can never differ |
| Templates | One `PrintPreset` row per user and document type, holding a `version: 2` config | No row, or a row with another `config_version`, means the built-in default |

## Code layout and ownership

```
backend/print_presets/                      schema, defaults, validation
frontend/src/api/printTemplates.ts          config types + API calls (CONTRACT)
frontend/src/features/pdf/types.ts          document model + render API (CONTRACT)
frontend/src/components/pdf/                pdfcn components and themes (vendored)
frontend/src/features/pdf/adapters/         API detail payload -> PdfDocumentModel
frontend/src/features/pdf/document/         BusinessDocument and its sections
frontend/src/features/pdf/render/           renderer core, worker, client, fonts
frontend/src/features/pdf/samples.ts        sample models for the template editor
frontend/src/features/pdf/components/       preview, download/print actions
frontend/src/features/pdf/editor/           template editor panels
frontend/src/pages/PrintTemplatesPage.tsx   template list + editor screen
```

## Data flow

`detail payload -> adapter -> PdfDocumentModel` (plain data) `+ config
-> renderPdf() -> worker -> Uint8Array -> preview / download / print`.

The quote and delivery-note detail payloads carry the stored customer, company,
tax and item text captured when the quote was saved (plus the live company logo
URL), so PDFs reflect the document as saved without fetching the live company
record.

`PdfDocumentModel` and the config cross `postMessage`, so they hold plain data
only: no React nodes, functions or class instances.

## Config version 2

The types in `api/printTemplates.ts` are the source of truth for the shape, and
`backend/print_presets/` validates every saved config against the same rules.
Every key the document type can print is required.

### What each document type can print

A template offers, holds and accepts only what its document type can print
(`NOT_PRINTED` in `print_presets/schema.py`). Anything else is rejected on save.

| Type | Has no |
|---|---|
| quote | `doc.reference` field, `receiver_line` |
| delivery_note | `totals` section, `totals.*` fields, `unit_price` and `total_price` columns, `totals_after` text blocks, `currency` |

| Key | Holds |
|---|---|
| `version` | 2 |
| `document_type` | `quote`, `delivery_note` |
| `title` | the document heading, max 80 |
| `number_label` | the label beside the document number, max 80 |
| `sections` | every printable section id once, in print order: `{id, visible, label}`; `label` is optional and may be null |
| `fields` | every printable field id: `{visible, label}`; `label` may be null |
| `item_columns` | the table columns in order: `{id, visible, label}` |
| `custom_blocks` | up to 8 text blocks: `{id, placement, title, content, order}`; title max 120, content max 2000, `order` optional |

The template editor reorders, shows, hides and relabels sections, fields and
columns, removes columns, adds blank custom ones, places and orders text blocks,
and resets to the built-in default. The other keys are below.

| Key | Rule | Default |
|---|---|---|
| `style.theme` | one of the 9 pdfcn presets: `blueprint`, `corporate`, `elegant`, `executive`, `forest`, `minimal`, `modern`, `professional`, `vivid` | `modern` |
| `style.accent_color` | `#rrggbb` or null (= theme colour) | null |
| `style.font` | `theme`, `sans`, `serif` | `theme` |
| `style.page_size` | `a4`, `letter` | `a4` |
| `style.density` | `compact`, `comfortable`, `spacious` | `comfortable` |
| `style.table_style` | `line`, `grid`, `minimal`, `striped`, `bordered`, `primary-header` | `line` |
| `style.header_layout` | `logo-left`, `logo-right`, `centered` | `logo-left` |
| `style.logo_size` | `small`, `medium`, `large` | `medium` |
| `style.running_header` | boolean: slim header on pages 2+ | true |
| `currency` | quote only: text, max 8, may be empty | `"SAR"` |
| `due_days` | integer 0-365 or null | quote 14, delivery note null |
| `terms_text` | text, max 2000; `{days}` becomes `due_days` | see below |
| `footer_text` | text, max 200 | `""` |
| `watermark` | text, max 40 | `""` |
| `signature_labels` | list of 1-4 texts, max 80 each | Received by, Signature, Date |
| `receiver_line` | delivery note only: which signature label gets the receiver's name, counted from 0 | 0 (the first) |

No text may contain markup, `javascript:`, event handler attributes or `url(`.

Section ids: `header, customer, items, totals, terms, signature, footer`. The footer is always the page band at the bottom, so its
position in the list has no effect.

Field ids: `company.name, company.email, company.phone, company.website,
company.logo, company.address, company.tax_code,
company.commercial_registration, customer.name, customer.phone, doc.title,
doc.number, doc.date, doc.due_date, doc.reference, doc.page_number,
totals.subtotal, totals.discount, totals.tax, totals.total`.

A delivery note's `doc.date` is its delivery date once it is delivered,
otherwise the date it was created.

Column ids bound to document data: `index, name, description, model_number,
manufacturer, quantity, unit_price, total_price`. Any other id is a custom blank
column.

`description` is the product description the line was saved with. It shows "–"
when it is empty or only repeats the name.

### Default labels

| | title | number_label | customer label | doc.due_date label |
|---|---|---|---|---|
| quote | Quotation | Quote no. | Prepared for | Valid until |
| delivery_note | Delivery Note | Delivery no. | Deliver to | Due date |

Labels carry no trailing colon or `#`; the layout separates label from value.
`doc.due_date` is visible only for quote by default.

Default `terms_text`: quote `This quote is valid for {days} days from the issue
date.`, delivery note empty. Company terms print first, then `terms_text`. If `{days}` is used while
`due_days` is null, that line is left out.

## Layout standards

- A4 or Letter, vector text, selectable and searchable, tagged, with title,
  author and language metadata.
- Header: seller identity on one side, document title and a label/value block
  (number, issue date, due/valid date, reference) on the other. Legal ids (tax
  and commercial registration) and address belong with the seller.
- Items table: header repeats on every page; a row splits across pages only when
  its description is very long (over 300 characters or 10 lines); text left,
  numbers right, with tabular figures and thousands separators.
- Totals: right-aligned under the numeric columns, kept together, the grand
  total the strongest number on the page. Currency beside money when set.
- A quote with a discount shows a discount line between subtotal and tax. With
  that line switched off, the subtotal is the amount after the discount, so the
  printed numbers still add up. Cost and profit never reach a PDF.
- Totals, signature and each text block never split across pages.
- Footer on every page: footer text and `Page x of y`. Pages 2+ get a slim
  running header with company, title and number.
- Works in black and white; text contrast at least 4.5:1, including any accent
  colour the user picks (choose black or white text on accent automatically).
- Direction is decided per text: Arabic values run right to left inside an
  otherwise left-to-right page.
- Never fail because of a character: normalize Arabic presentation forms and
  full-width forms, and show a placeholder glyph for anything still uncovered.
- File name: `<Title>-<number>-<customer>.pdf`, with characters Windows forbids
  removed; Arabic is allowed.
