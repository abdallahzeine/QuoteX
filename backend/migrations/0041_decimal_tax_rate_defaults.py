from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("backend", "0040_customeraction")]

    operations = [
        migrations.AlterField(
            model_name="quote",
            name="tax_rate",
            field=models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.00")),
        ),
        migrations.AlterField(
            model_name="salesorder",
            name="tax_rate",
            field=models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.00")),
        ),
        migrations.AlterField(
            model_name="invoice",
            name="tax_rate",
            field=models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.00")),
        ),
    ]
