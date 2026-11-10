def print_template_payload(template):
    preset = template.preset
    return {
        "document_type": template.document_type,
        "config": template.config,
        "is_factory": preset is None,
        "config_version": template.config_version,
        "id": preset.id if preset else None,
        "created_at": preset.created_at.isoformat() if preset and preset.created_at else None,
        "updated_at": preset.updated_at.isoformat() if preset and preset.updated_at else None,
    }
