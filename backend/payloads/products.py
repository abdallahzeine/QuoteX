def product_payload(product):
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "product_type": product.product_type,
        "manfacturer": product.manfacturer,
        "model_number": product.model_number,
        "cost_price": str(product.cost_price),
        "selling_price": str(product.selling_price),
        "profit_margin": float(product.profit_margin),
        "profit_amount": str(product.profit_amount),
    }


def bulk_delete_payload(result):
    return {
        "deleted": result.deleted,
        "blocked": result.blocked,
        "not_found": result.not_found,
    }
