def company_payload(company):
    return {
        "id": company.id,
        "name": company.name,
        "email": company.email or "",
        "phone": company.phone or "",
        "tax_code": company.tax_code or "",
        "commercial_registration": company.commercial_registration or "",
        "terms": company.terms or "",
        "street": company.street or "",
        "building": company.building or "",
        "area": company.area or "",
        "post_code": company.post_code or "",
        "add_no": company.add_no or "",
        "country": company.country or "",
        "city": company.city or "",
        "short_address": company.short_address or "",
        "website": company.website or "",
        "logo": company.logo.url if company.logo else None,
        "is_active": company.is_active,
    }


def _stats_payload(stats):
    return {**stats, "total": float(stats["total"])}


def company_stats_payload(stats):
    return {
        "quotes": _stats_payload(stats.quotes),
        "sales_orders": _stats_payload(stats.sales_orders),
        "invoices": _stats_payload(stats.invoices),
        "created_at": stats.created_at.isoformat() if stats.created_at else None,
    }
