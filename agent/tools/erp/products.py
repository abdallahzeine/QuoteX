"""Product catalogue tools (SPEC 8.3).

The tool name ``manufacturer`` is the wire name ``manfacturer`` (``_adapter.SPELLING``,
applied in both directions).
"""

from backend.payloads.products import bulk_delete_payload, product_payload
from backend.services import products

from agent.tools.base import Risk, ToolResult

from ._adapter import (PAGE_ARG, erp_tool, id_arg, page_result, record_ref, record_result,
                       text_arg, to_tool_names, to_wire)

PRODUCT_ID = id_arg("product")
MONEY = 'An amount with up to two decimals, as a string, e.g. "125.50".'
FIELDS = {
    "name": text_arg("Product name.", max_length=100),
    "description": text_arg("Description."),
    "product_type": text_arg("Type or category.", max_length=50),
    "manufacturer": text_arg("Manufacturer or brand.", max_length=100),
    "model_number": text_arg("Model number.", max_length=50),
    "cost_price": text_arg(f"Cost price. {MONEY}"),
    "selling_price": text_arg(f"Selling price. {MONEY}"),
}
# The product form requires both prices (> 0, selling not below cost).
REQUIRED = ("name", "cost_price", "selling_price")
PRODUCT_SCHEMA = {"type": "object", "properties": FIELDS, "required": list(REQUIRED),
                  "additionalProperties": False}
WIRE_FIELDS = ("name", "description", "product_type", "manfacturer", "model_number",
               "cost_price", "selling_price")


def _ref(product):
    return record_ref("product", product.id, product.name)


def _search(ctx, args):
    page = products.list_products(search=args.get("search", "").strip(),
                                  page=args.get("page", 1))
    return page_result(page, product_payload, kind="product", noun="product")


def _get(ctx, args):
    product = products.get_product(args["product_id"])
    return record_result(product_payload(product), ref=_ref(product),
                         summary=f'Product "{product.name}".')


def _create(ctx, args):
    product = products.create_product(to_wire(args))
    return record_result(product_payload(product), ref=_ref(product),
                         summary=f'Created product "{product.name}".')


def _bulk_create(ctx, args):
    created = products.create_products([to_wire(row) for row in args["products"]])
    content = {"created": [to_tool_names(product_payload(product)) for product in created]}
    count = len(created)
    return ToolResult(content=content, refs=[_ref(product) for product in created],
                      summary=f"Created {count} product{'' if count == 1 else 's'}.")


def _update(ctx, args):
    current = product_payload(products.get_product(args["product_id"]))
    data = {field: current[field] for field in WIRE_FIELDS}
    data |= to_wire(args, exclude=("product_id",))
    product = products.update_product(args["product_id"], data)
    return record_result(product_payload(product), ref=_ref(product),
                         summary=f'Updated product "{product.name}".')


def _delete(ctx, args):
    result = products.delete_products(args["product_ids"])
    summary = (f"{result.deleted} deleted, {result.blocked} blocked (used on documents), "
               f"{result.not_found} not found.")
    return ToolResult(content=bulk_delete_payload(result), summary=summary,
                      is_error=result.deleted == 0)


TOOLS = (
    erp_tool(
        "product_search",
        "Search the product catalogue by name, model number or manufacturer, 10 per page. "
        "Returns a page envelope of products with prices and margins.",
        risk=Risk.READ, uses=("products.list_products",), handler=_search,
        properties={"search": text_arg("Text to look for."), "page": PAGE_ARG},
    ),
    erp_tool(
        "product_get",
        "Get one product.",
        risk=Risk.READ, uses=("products.get_product",), handler=_get,
        properties={"product_id": PRODUCT_ID}, required=("product_id",),
    ),
    erp_tool(
        "product_create",
        "Create one product. Search first to avoid duplicates. For several products use "
        "product_bulk_create.",
        risk=Risk.WRITE, uses=("products.create_product",), handler=_create,
        properties=FIELDS, required=REQUIRED,
    ),
    erp_tool(
        "product_bulk_create",
        "Create several products at once (all or nothing). Errors name the row by its index, "
        "which is 0-based: index 0 is the first product in the list.",
        risk=Risk.WRITE, uses=("products.create_products",), handler=_bulk_create,
        properties={"products": {"type": "array", "minItems": 1, "maxItems": 100,
                                 "items": PRODUCT_SCHEMA}},
        required=("products",),
    ),
    erp_tool(
        "product_update",
        "Change a product. Give only the fields to change. Existing documents keep their "
        "prices.",
        risk=Risk.WRITE, uses=("products.get_product", "products.update_product"),
        handler=_update, properties={"product_id": PRODUCT_ID, **FIELDS},
        required=("product_id",), min_properties=2,
    ),
    erp_tool(
        "product_delete",
        "Delete one or more products permanently. Products used on any document are kept. "
        "The result gives three counts: deleted, blocked (used on documents) and not_found; "
        "search again to see which products remain.",
        risk=Risk.DESTRUCTIVE, uses=("products.delete_products",), handler=_delete,
        properties={"product_ids": {"type": "array", "minItems": 1, "maxItems": 100,
                                    "uniqueItems": True,
                                    "items": {"type": "integer", "minimum": 1}}},
        required=("product_ids",),
    ),
)
