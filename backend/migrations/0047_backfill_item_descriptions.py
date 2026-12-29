"""Show product descriptions on existing documents and saved templates.

Existing lines take their product's description as it is today; a delivery note
line has no link to a quote line, so it takes it from the product too.  Saved
templates get the new column right after the item name.  No dates change.
"""

from django.db import migrations

COLUMN = {"id": "description", "visible": True, "label": "Description"}


def fill_item_descriptions(apps, schema_editor):
    for name in ("QuoteItem", "DeliveryNoteItem"):
        items = apps.get_model("backend", name).objects.filter(product_description="")
        for item in items.exclude(product__description="").select_related("product"):
            item.product_description = item.product.description
            item.save(update_fields=["product_description"])


def add_description_column(apps, schema_editor):
    for preset in apps.get_model("backend", "PrintPreset").objects.all():
        config = preset.config
        columns = config.get("item_columns") if isinstance(config, dict) else None
        if not isinstance(columns, list):
            continue
        ids = [column.get("id") for column in columns]
        if COLUMN["id"] in ids:
            continue
        after = next((key for key in ("name", "index") if key in ids), None)
        columns.insert(ids.index(after) + 1 if after else 0, dict(COLUMN))
        # update_fields leaves updated_at alone.
        preset.save(update_fields=["config"])


class Migration(migrations.Migration):
    dependencies = [("backend", "0046_item_description_snapshots")]

    operations = [
        migrations.RunPython(fill_item_descriptions, migrations.RunPython.noop),
        migrations.RunPython(add_description_column, migrations.RunPython.noop),
    ]
