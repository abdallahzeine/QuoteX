from decimal import Decimal

from django.db import migrations, models


def backfill_cost_price(apps, schema_editor):
    QuoteItem = apps.get_model("backend", "QuoteItem")
    for item in QuoteItem.objects.select_related("product").iterator():
        cost = getattr(item.product, "cost_price", None) or Decimal("0")
        QuoteItem.objects.filter(pk=item.pk).update(cost_price=cost)


class Migration(migrations.Migration):
    dependencies = [
        ("backend", "0030_useraisettings"),
    ]

    operations = [
        migrations.AddField(
            model_name="quoteitem",
            name="cost_price",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=10),
        ),
        migrations.RunPython(backfill_cost_price, migrations.RunPython.noop),
    ]
