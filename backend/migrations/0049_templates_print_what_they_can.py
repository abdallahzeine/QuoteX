"""Saved templates keep only what their document type can print.

Delivery notes lose totals and prices, quotes lose the reference and get the
discount line, and a delivery note gets the choice of which signature line takes
the receiver's name. Everything else stays as it was set. No dates change.
"""

from django.db import migrations

TOTAL_FIELDS = ("totals.subtotal", "totals.tax", "totals.total")
PRICE_COLUMNS = ("unit_price", "total_price")
DISCOUNT_FIELD = {"visible": True, "label": "Discount"}
# The block placement that follows each section.
AFTER = {
    "header": "header_after",
    "customer": "customer_after",
    "items": "items_after",
    "terms": "terms_after",
}


def _replacement(sections):
    """Where text that printed after the totals goes, so it stays in place."""
    ids = [section.get("id") for section in sections]
    at = ids.index("totals") if "totals" in ids else len(ids)
    before, after = ids[:at], ids[at + 1 :]
    if before and before[-1] in AFTER:
        return AFTER[before[-1]]
    if after and after[0] == "terms":
        return "terms_before"
    return next((AFTER[key] for key in reversed(before) if key in AFTER), "header_after")


def _clean_delivery_note(config):
    sections = config.get("sections")
    blocks = config.get("custom_blocks")
    if isinstance(sections, list) and isinstance(blocks, list):
        target = _replacement(sections)

        def order(block):
            return block.get("order", 0)

        staying = sorted((b for b in blocks if b.get("placement") == target), key=order)
        moving = sorted((b for b in blocks if b.get("placement") == "totals_after"), key=order)
        if moving:
            # What was at the new place printed above the totals, so it stays first;
            # "before terms" is below them instead.
            joined = moving + staying if target == "terms_before" else staying + moving
            for index, block in enumerate(joined):
                block["placement"] = target
                block["order"] = index
    if isinstance(sections, list):
        config["sections"] = [s for s in sections if s.get("id") != "totals"]
    fields = config.get("fields")
    if isinstance(fields, dict):
        for key in TOTAL_FIELDS:
            fields.pop(key, None)
    columns = config.get("item_columns")
    if isinstance(columns, list):
        config["item_columns"] = [c for c in columns if c.get("id") not in PRICE_COLUMNS]
    config.pop("currency", None)
    config.setdefault("receiver_line", 0)


def clean_templates(apps, schema_editor):
    for preset in apps.get_model("backend", "PrintPreset").objects.all():
        config = preset.config
        if not isinstance(config, dict):
            continue
        if preset.document_type == "delivery_note":
            _clean_delivery_note(config)
        elif isinstance(config.get("fields"), dict):
            config["fields"].pop("doc.reference", None)
            config["fields"].setdefault("totals.discount", dict(DISCOUNT_FIELD))
        # update_fields leaves updated_at alone.
        preset.save(update_fields=["config"])


class Migration(migrations.Migration):
    dependencies = [("backend", "0048_discounts_and_recovery")]

    operations = [migrations.RunPython(clean_templates, migrations.RunPython.noop)]
