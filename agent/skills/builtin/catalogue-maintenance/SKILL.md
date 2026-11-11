---
name: catalogue-maintenance
description: Create products in bulk, edit catalogue entries, or clean up explicitly selected unused products.
---
# Catalogue maintenance

Do only what the user asked. Use ids from tool results, never guessed ids.

## Find products
1. Call `product_search` with `search`. Ask for the next page while `has_next` is true.
2. Resolve each name to an id before editing or deleting.
3. Compare the user's rows with the existing products. If a match is ambiguous or similar, ask the user; never overwrite a similarly named product.

## Create products
1. Use `product_create` for one product and `product_bulk_create` with `products` for several (at most 100 per call).
2. Each product needs `name`, `cost_price` and `selling_price`. Money is a decimal string such as "125.50". Both prices must be positive and `selling_price` must be at least `cost_price`.
3. Optional fields: `description`, `product_type`, `manufacturer`, `model_number`.
4. Keep the user's row order and match each entry of the `created` list to its input row by position.
5. Bulk creation is all or nothing: one invalid row saves nothing. Each error names its row by a 0-based index (0 is the first row) and the field.
6. On an error, report the failed row indexes and fields. Correct the batch and send it again only when the user agrees.
7. On success, report the created ids. Never send the same rows again.

## Edit products
1. Call `product_get` when you need the current values.
2. Call `product_update` with `product_id` and only the fields the user wants changed.

## Delete products (only when asked)
1. Deletion is permanent. Call `product_delete` only with the `product_ids` the user explicitly selected.
2. Normal tool approvals apply.
3. A product used on a document is blocked from deletion. Do not delete documents or change history to get around it.
4. The result gives three counts: deleted, blocked and not found. It does not say which product was which. Report the three counts separately.
5. To see which products remain, search again.
6. Stop once the requested rows are created, edited or accounted for.
