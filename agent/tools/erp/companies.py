"""Company (the user's own business profiles) tools (SPEC 8.3). Contract stub: the
declarations are final, the handlers are not written yet. Follow ``taxes.py``.

No logo: the agent has no file channel (SPEC 1.2); ``files`` is never passed.
Wire names: ``additional_number`` is ``add_no`` (RENAMES), in both directions: arguments go
through ``to_wire(args, RENAMES)`` and every result through ``record_result(...,
renames=RENAMES)`` or ``page_result(..., renames=RENAMES)``, so output never says
``add_no``. Refs: ``record_ref("company",
id, name)``. Payloads: ``payloads.companies.company_payload``, ``company_stats_payload``.
"""

from agent.tools.base import Risk

from ._adapter import PAGE_ARG, erp_tool, id_arg, text_arg

RENAMES = {"additional_number": "add_no"}
COMPANY_ID = id_arg("company")
FIELDS = {
    "name": text_arg("Company name.", max_length=200),
    "email": text_arg("Email address."),
    "phone": text_arg("Phone number."),
    "tax_code": text_arg("Tax registration number."),
    "commercial_registration": text_arg("Commercial registration number."),
    "terms": text_arg("Default terms printed on documents."),
    "street": text_arg("Street."),
    "building": text_arg("Building number."),
    "area": text_arg("Area or district."),
    "post_code": text_arg("Postal code."),
    "additional_number": text_arg("Additional address number."),
    "country": text_arg("Country."),
    "city": text_arg("City."),
    "short_address": text_arg("Short national address."),
    "website": text_arg("Website URL."),
    "is_active": {"type": "boolean", "description": "Whether documents can use it."},
}


def _list(ctx, args):
    """``companies.list_companies(search, status, page)``; ``page_result(page,
    company_payload, kind="company", noun="company", plural="companies",
    renames=RENAMES)``."""
    raise NotImplementedError


def _get(ctx, args):
    """``companies.get_company`` and ``companies.get_company_stats``; content is
    ``company_payload`` plus ``"stats": company_stats_payload(...)``."""
    raise NotImplementedError


def _create(ctx, args):
    """``companies.create_company(to_wire(args, RENAMES))``; ``company_payload``."""
    raise NotImplementedError


def _update(ctx, args):
    """``companies.get_company`` merged with the given fields (as ``taxes._update``), then
    ``companies.update_company``; ``company_payload``."""
    raise NotImplementedError


def _delete(ctx, args):
    """``companies.get_company`` for the label, then ``companies.delete_company(id,
    force)``. Without force a linked company raises Conflict: the error result's details
    carry ``code`` "restricted" and the ``stats``."""
    raise NotImplementedError


TOOLS = (
    erp_tool(
        "company_list",
        "List your own company profiles (the businesses that issue documents), active ones "
        "first, 9 per page. Returns a page envelope of companies.",
        risk=Risk.READ, uses=("companies.list_companies",), handler=_list,
        properties={"search": text_arg("Text to look for in name, email, tax code, city..."),
                    "status": {"type": "string", "enum": ["active", "inactive"]},
                    "page": PAGE_ARG},
    ),
    erp_tool(
        "company_get",
        "Get one company profile with document statistics.",
        risk=Risk.READ, uses=("companies.get_company", "companies.get_company_stats"),
        handler=_get, properties={"company_id": COMPANY_ID}, required=("company_id",),
    ),
    erp_tool(
        "company_create",
        "Create a company profile. Logos cannot be set here; the user uploads them in the "
        "app.",
        risk=Risk.WRITE, uses=("companies.create_company",), handler=_create,
        properties=FIELDS, required=("name",), renames=RENAMES,
    ),
    erp_tool(
        "company_update",
        "Change a company profile. Give only the fields to change.",
        risk=Risk.WRITE, uses=("companies.get_company", "companies.update_company"),
        handler=_update, properties={"company_id": COMPANY_ID, **FIELDS},
        required=("company_id",), min_properties=2, renames=RENAMES,
    ),
    erp_tool(
        "company_delete",
        "Delete a company profile permanently. Refused when quotes, sales orders or invoices "
        "use it, unless force is true: the documents are kept and lose their company. Only "
        "use force when the user asked for it.",
        risk=Risk.DESTRUCTIVE, uses=("companies.get_company", "companies.delete_company"),
        handler=_delete,
        properties={"company_id": COMPANY_ID,
                    "force": {"type": "boolean", "description": "Delete even if linked."}},
        required=("company_id",),
    ),
)
