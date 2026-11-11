"""Product catalogue tools (SPEC 8.3). Contract stub: the declarations are final, the
handlers are not written yet. Follow ``taxes.py``.

The tool name ``manufacturer`` is the wire name ``manfacturer`` (``_adapter.SPELLING``,
applied in both directions). Refs: ``record_ref("product", id, name)``. Payloads:
``payloads.products.product_payload``, ``bulk_delete_payload``.
"""

from agent.tools.base import Risk

from ._adapter import PAGE_ARG, erp_tool, id_arg, text_arg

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


def _search(ctx, args):
    """``products.list_products(search, page)``; ``page_result(page, product_payload,
    kind="product", noun="product")``."""
    raise NotImplementedError


def _get(ctx, args):
    """``products.get_product(product_id)``; ``product_payload``."""
    raise NotImplementedError


def _create(ctx, args):
    """``products.create_product(to_wire(args))``; ``product_payload``."""
    raise NotImplementedError


def _bulk_create(ctx, args):
    """``products.create_products([to_wire(row) for row in args["products"]])``; content
    ``{"created": [product_payload...]}``, one ref per product. Nothing is saved when a
    row fails: the error details list ``{"index", "fields"}`` per bad row."""
    raise NotImplementedError


def _update(ctx, args):
    """``products.get_product`` merged with the given fields (as ``taxes._update``), then
    ``products.update_product``; ``product_payload``."""
    raise NotImplementedError


def _delete(ctx, args):
    """``products.delete_products(product_ids)``; content ``bulk_delete_payload``: the
    counts ``deleted``, ``blocked`` and ``not_found`` (the service returns no ids);
    ``is_error`` only when nothing was deleted; summary counts each."""
    raise NotImplementedError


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
        "Create several products at once (all or nothing). Errors name the row index.",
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
