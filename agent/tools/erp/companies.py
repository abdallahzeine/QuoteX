"""Company (the user's own business profiles) tools (SPEC 8.3).

No logo: the agent has no file channel (SPEC 1.2); ``files`` is never passed. The tool
name ``additional_number`` is the wire name ``add_no`` (RENAMES), in both directions.
"""

from backend.payloads.companies import company_payload, company_stats_payload
from backend.services import companies

from agent.tools.base import Risk

from ._adapter import (PAGE_ARG, deleted_result, erp_tool, id_arg, page_result, record_ref,
                       record_result, text_arg, to_wire)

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


def _ref(company):
    return record_ref("company", company.id, company.name)


def _list(ctx, args):
    page = companies.list_companies(search=args.get("search", "").strip(),
                                    status=args.get("status", ""), page=args.get("page", 1))
    return page_result(page, company_payload, kind="company", noun="company",
                       plural="companies", renames=RENAMES)


def _get(ctx, args):
    company = companies.get_company(args["company_id"])
    stats = companies.get_company_stats(company.id)
    payload = {**company_payload(company), "stats": company_stats_payload(stats)}
    return record_result(payload, ref=_ref(company), renames=RENAMES,
                         summary=f'Company "{company.name}" with document statistics.')


def _create(ctx, args):
    company = companies.create_company(to_wire(args, RENAMES))
    return record_result(company_payload(company), ref=_ref(company), renames=RENAMES,
                         summary=f'Created company "{company.name}".')


def _update(ctx, args):
    current = company_payload(companies.get_company(args["company_id"]))
    data = {key: value for key, value in current.items() if key not in ("id", "logo")}
    data |= to_wire(args, RENAMES, exclude=("company_id",))
    company = companies.update_company(args["company_id"], data)
    return record_result(company_payload(company), ref=_ref(company), renames=RENAMES,
                         summary=f'Updated company "{company.name}".')


def _delete(ctx, args):
    ref = _ref(companies.get_company(args["company_id"]))
    companies.delete_company(args["company_id"], force=args.get("force", False))
    return deleted_result(ref, f'Deleted company "{ref.label}".')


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
