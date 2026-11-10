from .common import page_envelope


def tax_payload(tax):
    return {
        "id": tax.id,
        "name": tax.name,
        "rate": str(tax.rate),
        "percentage": float(tax.get_percentage()),
        "description": tax.description or "",
        "is_active": tax.is_active,
        "created_at": tax.created_at.isoformat(),
    }


def tax_list_payload(page):
    data = page_envelope(page, tax_payload)
    # F14: the existing tax list does not include this pagination key.
    del data["page_size"]
    return data
