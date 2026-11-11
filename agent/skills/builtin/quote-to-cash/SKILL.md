---
name: quote-to-cash
description: Create or edit quotes, convert requested sales documents, and record invoice payments or requested reversals.
---
# Quote to cash

Do only what the user asked. A request for a quote ends at the quote. Use ids from tool results, never guessed ids.

## Find the records
1. Find the customer with `customer_search` and each product with `product_search`. Use `company_list` and `tax_list` only when the user names a company or a tax profile. Every result has an `id`.
2. Results come in pages: ask for the next page while `has_next` is true.
3. If several records match, ask the user which one before any write.

## Create a quote
1. Call `quote_create` with `customer_id` and `items`.
2. Each item has `product_id`, `quantity` (a whole number, at least 1) and `unit_price` (a decimal string such as "125.50").
3. `unit_price` is the product's `selling_price` from `product_search` or `product_get`, unless the user gives a price.
4. Leave out `cost_price` unless the user gives one; it then defaults to the product's cost.
5. Set `company_id` only when the user names a company. Set `tax_id` only when the user names a tax profile or asks for tax. Otherwise leave both out.

## Edit a quote
`quote_update` replaces the whole quote. Anything you leave out is lost.
1. Call `quote_get` with `quote_id` first.
2. Build the `quote_update` input from the `quote_get` output, with `quote_id`:
   - `customer` (an object): `customer_id` is `customer.id`.
   - `company` (an object or null): `company_id` is `company.id`, or null when `company` is null.
   - `tax_profile` (an object or null): `tax_id` is `tax_profile.id`, or null when `tax_profile` is null.
   - `items`: send every entry as an item with `product_id` from `product.id`, and `quantity`, `unit_price` and `cost_price` copied unchanged (a missing cost would reset to the product's current cost).
3. Keep the quote's current `company_id` and `tax_id` unless the user asks to change them. Both are always sent; null means none.
4. Change only what the user asked for and preserve every other value. A line you leave out is deleted.
5. Saving copies the tax profile's current rate again, so the total can differ from before. Report the new total.
6. A converted quote refuses edits. Tell the user; do not revert documents unless they ask.

## Convert documents (only when asked)
1. `sales_order_create` with `quote_id` copies and locks the quote's prices, tax and items. A quote has one sales order.
2. `delivery_note_create` with `source` ("quote" or "sales_order") and `source_id`.
3. `invoice_create` with `source` ("quote", "sales_order" or "delivery_note") and `source_id`. `delivery_note_id` is optional, only with source "sales_order", and must belong to that order.
4. A quote, its sales order and all their delivery notes share one invoice. If `invoice_create` reports an existing invoice id, read it with `invoice_get`; do not create another.
5. `quote_get` shows the documents linked directly to the quote. `sales_order_get` shows the order's delivery notes and invoice.

## Record a payment (only when asked)
1. Call `invoice_get` and check whether it is paid.
2. Call `invoice_set_payment` with `invoice_id` and `paid` true. It sets the paid date to now; you cannot choose another date, so tell the user if they asked for one.
3. `payment_method` and `payment_reference` are optional. Leaving one out keeps its stored value; an empty string clears it.
4. `paid` false marks the invoice unpaid and clears the paid date, method and reference. Payment fields sent with it are ignored.
5. A call that matches the current state is refused. Report that state; do not retry.

## Delete or revert (only when explicitly asked)
1. Read the linked records first and tell the user which documents the action affects. Normal tool approvals apply.
2. `invoice_revert` permanently deletes the invoice, even if paid.
3. `delivery_note_revert` permanently deletes the note and its linked invoices, paid ones included.
4. `sales_order_revert` permanently deletes the order with its delivery notes and invoices, paid ones included, and unlocks the quote.
5. `quote_delete` is permanent and refused once the quote is converted.
6. Never revert to work around a validation or permission error.
7. Report the resulting ids, totals and status from the tool results, then stop.
