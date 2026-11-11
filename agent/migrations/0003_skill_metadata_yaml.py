from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("agent", "0002_active_time_check_results_and_hints")]
    operations = [migrations.AddField(
        model_name="skill", name="metadata_yaml",
        field=models.TextField(blank=True, default=""),
    )]
