"""Add stored snapshot fields and updated_at to quotes and delivery-note items."""

from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [("backend", "0042_quote_only_schema")]

    operations = [
        migrations.AddField(
            model_name="quote",
            name="company_snapshot",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="quote",
            name="customer_name",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="quote",
            name="customer_phone",
            field=models.CharField(blank=True, default="", max_length=30),
        ),
        migrations.AddField(
            model_name="quote",
            name="tax_name",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="quote",
            name="updated_at",
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.AddField(
            model_name="quoteitem",
            name="product_manufacturer",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="quoteitem",
            name="product_model_number",
            field=models.CharField(blank=True, default="", max_length=50),
        ),
        migrations.AddField(
            model_name="quoteitem",
            name="product_name",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="deliverynoteitem",
            name="product_manufacturer",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="deliverynoteitem",
            name="product_model_number",
            field=models.CharField(blank=True, default="", max_length=50),
        ),
        migrations.AddField(
            model_name="deliverynoteitem",
            name="product_name",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
    ]
