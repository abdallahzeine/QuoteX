from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("backend", "0045_longer_phone_numbers")]

    operations = [
        migrations.AddField(
            model_name="quoteitem",
            name="product_description",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="deliverynoteitem",
            name="product_description",
            field=models.TextField(blank=True, default=""),
        ),
    ]
