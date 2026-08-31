# Generated for customer follow-up actions.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("backend", "0039_deliverynote_quote_invoice_quote_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="CustomerAction",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("title", models.CharField(max_length=200, verbose_name="Title")),
                (
                    "note",
                    models.TextField(blank=True, default="", verbose_name="Note"),
                ),
                (
                    "done",
                    models.BooleanField(default=False, verbose_name="Completed"),
                ),
                (
                    "due_date",
                    models.DateField(
                        blank=True, null=True, verbose_name="Due Date"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "customer",
                    models.ForeignKey(
                        on_delete=models.deletion.CASCADE,
                        related_name="actions",
                        to="backend.coustomer",
                    ),
                ),
            ],
            options={
                "verbose_name": "Customer Action",
                "verbose_name_plural": "Customer Actions",
                "ordering": ["done", "due_date", "-created_at"],
            },
        ),
    ]
