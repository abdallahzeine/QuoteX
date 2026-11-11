"""Tax profile tools: the reference ERP toolset (SPEC 8.3).

Pattern for every ERP module:
- Private handlers ``_<verb>(ctx, args) -> ToolResult``. Arguments are already validated
  against the schema, so required keys are indexed directly and optional ones use .get.
- A handler calls one or two service functions and builds the result from
  ``backend.payloads``. No ORM, no business rules, no try/except: ``erp_tool`` turns a
  ``ServiceError`` into an error result.
- One ``_ref(record)`` helper per record kind; every result carries refs and a one-line
  summary naming the record.
- The module exposes ``TOOLS``, a tuple of ``erp_tool`` declarations.
"""

from backend.payloads.taxes import tax_payload
from backend.services import taxes

from agent.tools.base import Risk

from ._adapter import (PAGE_ARG, deleted_result, erp_tool, id_arg, page_result,
                       record_ref, record_result, text_arg, to_wire)

FIELDS = ("name", "rate", "description", "is_active")
RATE_ARG = text_arg('Tax rate as a fraction from 0 to 1, as a string: "0.15" means 15%.')
NAME_ARG = text_arg("Name of the tax profile, e.g. VAT.", max_length=100)
DESCRIPTION_ARG = text_arg("Optional description.")
ACTIVE_ARG = {"type": "boolean", "description": "Whether new quotes can use this tax profile."}
TAX_ID = id_arg("tax profile")


def _ref(tax):
    return record_ref("tax", tax.id, tax.name)


def _percent(tax):
    return f"{float(tax.get_percentage()):g}%"


def _list(ctx, args):
    page = taxes.list_taxes(search=args.get("search", "").strip(), page=args.get("page", 1))
    return page_result(page, tax_payload, kind="tax", noun="tax profile")


def _create(ctx, args):
    tax = taxes.create_tax(to_wire(args))
    return record_result(tax_payload(tax), ref=_ref(tax),
                         summary=f'Created tax profile "{tax.name}" ({_percent(tax)}).')


def _update(ctx, args):
    current = tax_payload(taxes.get_tax(args["tax_id"]))
    data = {field: current[field] for field in FIELDS} | to_wire(args, exclude=("tax_id",))
    tax = taxes.update_tax(args["tax_id"], data)
    return record_result(tax_payload(tax), ref=_ref(tax),
                         summary=f'Updated tax profile "{tax.name}" ({_percent(tax)}).')


def _set_active(ctx, args):
    tax = taxes.set_tax_active(args["tax_id"], active=args["active"])
    verb = "Activated" if tax.is_active else "Deactivated"
    return record_result(tax_payload(tax), ref=_ref(tax),
                         summary=f'{verb} tax profile "{tax.name}".')


def _delete(ctx, args):
    ref = _ref(taxes.get_tax(args["tax_id"]))
    taxes.delete_tax(args["tax_id"])
    return deleted_result(ref, f'Deleted tax profile "{ref.label}".')


TOOLS = (
    erp_tool(
        "tax_list",
        "List tax profiles, active ones first, 10 per page. Optionally filter by text in the "
        "name or description. Returns a page envelope (count, page, num_pages, has_next, "
        "results); each result has id, name, rate (a fraction such as \"0.1500\"), "
        "percentage, description and is_active.",
        risk=Risk.READ, uses=("taxes.list_taxes",), handler=_list,
        properties={"search": text_arg("Text to look for in the name or description."),
                    "page": PAGE_ARG},
    ),
    erp_tool(
        "tax_create",
        "Create a tax profile. Quotes copy the rate of the profile they use. Returns the "
        "new tax profile.",
        risk=Risk.WRITE, uses=("taxes.create_tax",), handler=_create,
        properties={"name": NAME_ARG, "rate": RATE_ARG, "description": DESCRIPTION_ARG,
                    "is_active": ACTIVE_ARG},
        required=("name", "rate"),
    ),
    erp_tool(
        "tax_update",
        "Change a tax profile. Give only the fields to change; the others keep their "
        "values. Documents already created keep the rate they were created with.",
        risk=Risk.WRITE, uses=("taxes.get_tax", "taxes.update_tax"), handler=_update,
        properties={"tax_id": TAX_ID, "name": NAME_ARG, "rate": RATE_ARG,
                    "description": DESCRIPTION_ARG, "is_active": ACTIVE_ARG},
        required=("tax_id",), min_properties=2,
    ),
    erp_tool(
        "tax_set_active",
        "Activate or deactivate a tax profile. Inactive profiles cannot be chosen for new "
        "quotes.",
        risk=Risk.WRITE, uses=("taxes.set_tax_active",), handler=_set_active,
        properties={"tax_id": TAX_ID, "active": ACTIVE_ARG},
        required=("tax_id", "active"),
    ),
    erp_tool(
        "tax_delete",
        "Delete a tax profile permanently. Refused while any quote uses it; deactivate it "
        "instead in that case.",
        risk=Risk.DESTRUCTIVE, uses=("taxes.get_tax", "taxes.delete_tax"), handler=_delete,
        properties={"tax_id": TAX_ID},
        required=("tax_id",),
    ),
)
