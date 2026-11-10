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
