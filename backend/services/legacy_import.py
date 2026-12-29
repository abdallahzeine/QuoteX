"""Reads a QuoteX 0.2 database as rows of the current tables.

QuoteX 0.2 stored no snapshots on its quotes, so the customer, company, tax and
product details are copied onto them here, as the old app would have shown them.
Writing the rows into the live database is ``data_import``'s job.
"""

from __future__ import annotations

import json
import sqlite3

from backend.models import COMPANY_SNAPSHOT_FIELDS

# The columns every 0.2 database has, per table.
OLD_COLUMNS = {
    "backend_company": (
        "id", "name", "email", "phone", "tax_code", "commercial_registration",
        "street", "building", "area", "post_code", "add_no", "country", "city",
        "short_address", "website", "logo", "is_active", "created_at",
        "updated_at", "terms",
    ),
    "backend_tax": (
        "id", "name", "rate", "description", "is_active", "created_at", "updated_at",
    ),
    "backend_product": (
        "id", "name", "description", "manfacturer", "model_number", "cost_price",
        "selling_price", "product_type",
    ),
    "backend_coustomer": ("id", "name", "phone"),
    "backend_quote": (
        "id", "created_at", "quote_date", "customer_profile_id", "tax_rate",
        "tax_profile_id", "company_profile_id",
    ),
    "backend_quoteitem": (
        "id", "unit_price", "quantity", "total_price", "product_id", "quote_id",
    ),
}

# Old records that point at something the file does not hold.
_BROKEN_LINKS = (
    (
        "quotes point to a customer",
        "SELECT COUNT(*) FROM backend_quote WHERE customer_profile_id IS NULL "
        "OR customer_profile_id NOT IN (SELECT id FROM backend_coustomer)",
    ),
    (
        "quotes point to a company",
        "SELECT COUNT(*) FROM backend_quote WHERE company_profile_id IS NOT NULL "
        "AND company_profile_id NOT IN (SELECT id FROM backend_company)",
    ),
    (
        "quotes point to a tax",
        "SELECT COUNT(*) FROM backend_quote WHERE tax_profile_id IS NOT NULL "
        "AND tax_profile_id NOT IN (SELECT id FROM backend_tax)",
    ),
    (
        "quote lines point to a product",
        "SELECT COUNT(*) FROM backend_quoteitem WHERE product_id IS NULL "
        "OR product_id NOT IN (SELECT id FROM backend_product)",
    ),
    (
        "quote lines point to a quote",
        "SELECT COUNT(*) FROM backend_quoteitem WHERE quote_id IS NULL "
        "OR quote_id NOT IN (SELECT id FROM backend_quote)",
    ),
)


def broken_links(con: sqlite3.Connection) -> list[str]:
    """Plain-English list of records that point at missing ones."""
    problems = []
    for what, sql in _BROKEN_LINKS:
        count = con.execute(sql).fetchone()[0]
        if count:
            problems.append(f"{count} {what} that is not in the file.")
    return problems


def read_rows(con: sqlite3.Connection) -> dict[str, list[dict]]:
    """The old data by current table name, every current column filled."""
    rows = {
        table: [
            dict(zip(columns, values))
            for values in con.execute(
                f"SELECT {', '.join(columns)} FROM {table} ORDER BY id"
            )
        ]
        for table, columns in OLD_COLUMNS.items()
    }
    companies = {row["id"]: row for row in rows["backend_company"]}
    taxes = {row["id"]: row for row in rows["backend_tax"]}
    customers = {row["id"]: row for row in rows["backend_coustomer"]}
    products = {row["id"]: row for row in rows["backend_product"]}

    # Optional product texts could be empty (NULL) in old versions.
    for product in products.values():
        for field in ("description", "manfacturer", "model_number", "product_type"):
            product[field] = product[field] or ""

    for quote in rows["backend_quote"]:
        customer = customers[quote["customer_profile_id"]]
        company = companies.get(quote["company_profile_id"])
        tax = taxes.get(quote["tax_profile_id"])
        # 0.2 applied an active tax profile's rate, and the quote's own otherwise.
        if tax is not None and tax["is_active"]:
            quote["tax_rate"] = tax["rate"]
            quote["tax_name"] = tax["name"] or ""
        else:
            quote["tax_name"] = ""
        quote["status"] = "active"
        quote["discount_type"] = ""
        quote["discount_value"] = quote["discount_amount"] = 0
        quote["updated_at"] = quote["created_at"]
        quote["customer_name"] = customer["name"]
        quote["customer_phone"] = customer["phone"] or ""
        quote["company_snapshot"] = (
            json.dumps({field: company[field] or "" for field in COMPANY_SNAPSHOT_FIELDS})
            if company
            else None
        )

    # Versions just after 0.2 already stored the cost on each line.
    item_columns = {row[1] for row in con.execute("PRAGMA table_info(backend_quoteitem)")}
    line_costs = (
        dict(con.execute("SELECT id, cost_price FROM backend_quoteitem"))
        if "cost_price" in item_columns
        else {}
    )
    for item in rows["backend_quoteitem"]:
        product = products[item["product_id"]]
        item["cost_price"] = line_costs.get(item["id"], product["cost_price"])
        item["product_name"] = product["name"] or ""
        item["product_model_number"] = product["model_number"]
        item["product_manufacturer"] = product["manfacturer"]
        item["product_description"] = product["description"]
    return rows
