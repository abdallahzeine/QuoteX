"""Collapse print presets to one editable template per (owner, document_type).

Previously a user could hold many named presets per document type and pick an
active one.  The product now exposes exactly one editable template per document
type: the user's customization, falling back to the factory default.  This
migration keeps the preset that was active (or the earliest one) per
owner/type, removes the name and selection machinery, and enforces the
one-row-per-owner/type invariant.
"""

from django.db import migrations, models


def _keep_one_preset_per_owner_and_type(apps, schema_editor):
    PrintPreset = apps.get_model("backend", "PrintPreset")
    PrintPresetSelection = apps.get_model("backend", "PrintPresetSelection")

    selections = {
        (selection.user_id, selection.document_type): selection.active_preset_id
        for selection in PrintPresetSelection.objects.exclude(active_preset=None)
    }

    # Group preset ids per owner/document_type, ordered by id.
    groups = {}
    for preset in PrintPreset.objects.order_by("owner_id", "document_type", "id"):
        groups.setdefault((preset.owner_id, preset.document_type), []).append(preset.id)

    to_delete = []
    for (owner_id, document_type), ids in groups.items():
        active_id = selections.get((owner_id, document_type))
        keep_id = active_id if active_id in ids else ids[0]
        to_delete.extend(preset_id for preset_id in ids if preset_id != keep_id)

    if to_delete:
        PrintPreset.objects.filter(id__in=to_delete).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("backend", "0036_print_preset_models"),
    ]

    operations = [
        migrations.RunPython(
            _keep_one_preset_per_owner_and_type,
            migrations.RunPython.noop,
        ),
        migrations.RemoveConstraint(
            model_name="printpreset",
            name="uniq_preset_owner_type_name",
        ),
        migrations.RemoveField(
            model_name="printpreset",
            name="name",
        ),
        migrations.AddConstraint(
            model_name="printpreset",
            constraint=models.UniqueConstraint(
                fields=("owner", "document_type"),
                name="uniq_preset_owner_type",
            ),
        ),
        migrations.DeleteModel(
            name="PrintPresetSelection",
        ),
    ]
