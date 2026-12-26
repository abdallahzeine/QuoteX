from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('agent', '0004_providers_thinking_memory')]

    operations = [
        migrations.AlterField(
            model_name='conversation',
            name='thinking',
            field=models.CharField(blank=True, choices=[('', 'Model default'), ('off', 'Off'),
                ('minimal', 'Minimal'), ('low', 'Low'), ('medium', 'Medium'), ('high', 'High'),
                ('xhigh', 'Extra high'), ('max', 'Maximum')], default='', max_length=10),
        ),
    ]
