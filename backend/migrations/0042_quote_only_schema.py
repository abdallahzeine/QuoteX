"""Drop sales orders, invoices and customer actions; delivery notes need a quote."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("backend", "0041_quote_only_data")]

    operations = [
        migrations.DeleteModel(name="CustomerAction"),
        migrations.DeleteModel(name="InvoiceItem"),
        migrations.DeleteModel(name="Invoice"),
        migrations.RemoveField(model_name="deliverynote", name="sales_order"),
        migrations.DeleteModel(name="SalesOrderItem"),
        migrations.DeleteModel(name="SalesOrder"),
        migrations.AlterField(
            model_name="deliverynote",
            name="quote",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="delivery_notes",
                to="backend.quote",
            ),
        ),
    ]
