---
name: quote-to-cash
description: Create or edit quotes, convert requested sales documents, and record invoice payments or requested reversals.
---
# Quote to cash

Resolve the requested customer and products with customer_search and product_search; use company_list and tax_list when the request needs those profiles. Follow pagination and resolve ambiguous matches before writes. Use existing IDs from tool results. Create only the documents the user requests; a request for a quote ends at the quote.

For a new quote, call quote_create with customer_id and items. Each item states product_id, positive integer quantity and unit_price (decimal string); state cost_price when supplied. Select company_id and tax_id only when appropriate to the request.

Before any quote_update, call quote_get first. The update replaces the complete quote: send customer_id, company_id, tax_id and every item, preserving all unchanged values. company_id and tax_id are required and explicitly null when absent. Each line must include product_id, quantity, unit_price and cost_price from the fetched quote. Omitted lines are deleted; an omitted cost would reset to the product's current cost. Updating re-copies the tax profile's current rate, which may differ from the quote's previous rate. Converted quotes refuse edits. Surface that restriction rather than reverting documents without authorization.

Convert only as requested. sales_order_create copies and locks a quote's prices, tax and items; a quote can have one sales order. delivery_note_create accepts a quote or sales_order source and source_id. invoice_create accepts quote, sales_order or delivery_note as source with source_id; delivery_note_id is optional only with the sales_order source and must belong to that order. A quote, its sales order and all their delivery notes share one invoice. If creation reports an existing invoice ID, inspect it with invoice_get instead of creating another. quote_get shows directly linked documents; sales_order_get shows the order's delivery notes and invoice.

Use invoice_get before recording a requested payment to inspect its state. invoice_set_payment with paid=true sets paid_at to now; omitted payment_method or payment_reference preserves its stored value, and an empty string clears it. paid=false clears the paid date, method and reference; supplied payment fields are ignored. An already matching state is refused, so report it without a redundant mutation.

For explicitly requested destructive work, inspect linked records and explain the affected documents before proceeding through normal tool approvals. invoice_revert permanently deletes the invoice even if paid. delivery_note_revert permanently deletes the note and linked invoices, including paid ones. sales_order_revert permanently cascades to its delivery notes and invoices, including paid invoices, and unlocks the quote. quote_delete is permanent and blocked after conversion. Never use reversals as an automatic workaround for validation or permission failures. Report the resulting IDs, totals and status from tool results; stop when the requested outcome is achieved.
