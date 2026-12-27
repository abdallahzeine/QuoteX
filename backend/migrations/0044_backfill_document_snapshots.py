"""Backfill stored customer, company, tax, and product snapshots on existing documents.

Stores the tax rate that is effective today (active tax profile's rate, or the
quote's existing manual rate when inactive/missing) so no existing quote total
changes. Company-less quotes keep company_snapshot=None.
"""

from django.db import migrations

COMPANY_SNAPSHOT_FIELDS = (
    "name",
    "email",
    "phone",
    "tax_code",
    "commercial_registration",
    "terms",
    "street",
    "building",
    "area",
    "post_code",
    "add_no",
    "country",
    "city",
    "short_address",
    "website",
)


def backfill_snapshots(apps, schema_editor):
    Quote = apps.get_model("backend", "Quote")
    QuoteItem = apps.get_model("backend", "QuoteItem")
    DeliveryNoteItem = apps.get_model("backend", "DeliveryNoteItem")

    quotes = Quote.objects.select_related(
        "customer_profile", "company_profile", "tax_profile"
    ).all()
    for quote in quotes:
        quote.customer_name = quote.customer_profile.name
        quote.customer_phone = quote.customer_profile.phone or ""
        if quote.company_profile_id:
            co = quote.company_profile
            quote.company_snapshot = {
                field: getattr(co, field) or "" for field in COMPANY_SNAPSHOT_FIELDS
            }
        else:
            quote.company_snapshot = None

        if quote.tax_profile_id and quote.tax_profile.is_active:
            quote.tax_rate = quote.tax_profile.rate
            quote.tax_name = quote.tax_profile.name
        else:
            quote.tax_name = ""

        if quote.created_at:
            quote.updated_at = quote.created_at

        quote.save(
            update_fields=[
                "customer_name",
                "customer_phone",
                "company_snapshot",
                "tax_rate",
                "tax_name",
                "updated_at",
            ]
        )

    for item in QuoteItem.objects.select_related("product").all():
        item.product_name = item.product.name
        item.product_model_number = item.product.model_number or ""
        item.product_manufacturer = item.product.manfacturer or ""
        item.save(
            update_fields=[
                "product_name",
                "product_model_number",
                "product_manufacturer",
            ]
        )

    for item in DeliveryNoteItem.objects.select_related("product").all():
        item.product_name = item.product.name
        item.product_model_number = item.product.model_number or ""
        item.product_manufacturer = item.product.manfacturer or ""
        item.save(
            update_fields=[
                "product_name",
                "product_model_number",
                "product_manufacturer",
            ]
        )


class Migration(migrations.Migration):
    dependencies = [("backend", "0043_quote_snapshots_and_updated_at")]

    operations = [
        migrations.RunPython(backfill_snapshots, migrations.RunPython.noop),
    ]
