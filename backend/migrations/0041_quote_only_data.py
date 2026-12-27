"""Data step before sales orders, invoices and customer actions are dropped.

The schema change is in 0042, so that this step commits or rolls back as a whole.
"""

from django.db import migrations

REMOVED_MODELS = ("salesorder", "salesorderitem", "invoice", "invoiceitem", "customeraction")
REMOVED_DOCUMENT_TYPES = ("sales_order", "invoice")
REMOVED_COUNTERS = ("SO", "INV")
# Payment details were only printed on invoices.  Saved templates of the other
# document types still list them, and validation would now reject the template.
REMOVED_SECTION = "payment_status"
REMOVED_FIELDS = ("payment.method", "payment.reference", "payment.paid_date")


def give_every_delivery_note_a_quote(apps, schema_editor):
    DeliveryNote = apps.get_model("backend", "DeliveryNote")
    notes = DeliveryNote.objects.filter(quote__isnull=True, sales_order__isnull=False)
    for note in notes.select_related("sales_order"):
        note.quote_id = note.sales_order.quote_id
        note.save(update_fields=["quote"])

    orphans = DeliveryNote.objects.filter(quote__isnull=True).order_by("delivery_number")
    numbers = ", ".join(orphans.values_list("delivery_number", flat=True))
    if numbers:
        raise RuntimeError(
            f"Upgrade stopped: delivery note(s) {numbers} have neither a quote nor a "
            "sales order. Every delivery note must belong to a quote. Nothing was "
            "changed; set the quote of these notes and run the upgrade again."
        )


def delete_removed_records(apps, schema_editor):
    apps.get_model("backend", "PrintPreset").objects.filter(
        document_type__in=REMOVED_DOCUMENT_TYPES
    ).delete()
    apps.get_model("backend", "DocumentCounter").objects.filter(
        doc_type__in=REMOVED_COUNTERS
    ).delete()
    # Takes the admin permissions of the removed models with it.
    apps.get_model("contenttypes", "ContentType").objects.filter(
        app_label="backend", model__in=REMOVED_MODELS
    ).delete()


def drop_payment_details_from_templates(apps, schema_editor):
    PrintPreset = apps.get_model("backend", "PrintPreset")
    # Rows of other config versions are ignored by the app, whatever they hold.
    for preset in PrintPreset.objects.filter(config_version=2):
        config = preset.config
        config["sections"] = [
            section for section in config["sections"] if section["id"] != REMOVED_SECTION
        ]
        for field_id in REMOVED_FIELDS:
            config["fields"].pop(field_id, None)
        preset.save(update_fields=["config"])


class Migration(migrations.Migration):
    dependencies = [
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("backend", "0040_customeraction"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.RunPython(give_every_delivery_note_a_quote, migrations.RunPython.noop),
        migrations.RunPython(delete_removed_records, migrations.RunPython.noop),
        migrations.RunPython(drop_payment_details_from_templates, migrations.RunPython.noop),
    ]
