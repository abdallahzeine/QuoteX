---
name: catalogue-maintenance
description: Create products in bulk, edit catalogue entries, or clean up explicitly selected unused products.
---
# Catalogue maintenance

Use product_search to find existing products and follow its pagination. Resolve names to IDs before editing or deleting. Compare the user's rows with existing entries and clarify ambiguous matches rather than overwriting a similarly named product.

Use product_bulk_create for multiple new products and product_create for a single new product. Each new product requires name, cost_price and selling_price. Both prices must be positive and selling_price must be at least cost_price; money is a decimal string. Optional fields are description, product_type, manufacturer and model_number. A bulk call accepts at most 100 products. Preserve the original input order and associate each returned success or validation error with its original row index. Bulk creation is atomic, all or nothing: a validation failure saves no rows. Error indexes are zero-based (0 is the first input row). Report failed row indexes and fields, correct the batch and resubmit only when authorized. After success, report the created IDs without resubmitting them.

For requested edits, use product_get when current values are needed, then send only the requested changed fields to product_update. Product deletion is permanent. Call product_delete only for the product_ids the user has explicitly selected for cleanup and follow normal tool approvals. Products used on documents are blocked from deletion. Its result reports deleted, blocked and not_found counts, without per-product outcomes; report the counts separately and search again to identify which products remain. Do not delete documents or change history to bypass an in-use product restriction. Stop once the requested rows are created, edited or accounted for in the cleanup result.
