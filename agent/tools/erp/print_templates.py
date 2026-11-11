"""Print template tools (SPEC 8.3).

Templates are per user: handlers pass ``ctx.user`` as the service's ``user``. The ref is
``print_template`` with the document type as id, pointing at the settings page.
"""

from backend.payloads.print_templates import print_template_payload
from backend.services import print_templates

from agent.tools.base import Risk

from ._adapter import erp_tool, record_ref, record_result

DOCUMENT_TYPE = {"type": "string", "enum": ["quote", "sales_order", "delivery_note", "invoice"],
                 "description": "Which document's print layout."}


def _result(payload, document_type, summary):
    ref = record_ref("print_template", document_type, f"Print template: {document_type}")
    return record_result(payload, ref=ref, summary=summary)


def _get(ctx, args):
    document_type = args["document_type"]
    if args.get("factory", False):
        config = print_templates.get_factory_print_template(document_type)
        payload = {"document_type": document_type, "config": config, "is_factory": True}
        return _result(payload, document_type,
                       f"Factory print template for {document_type}.")
    template = print_templates.get_print_template(ctx.user, document_type)
    source = "factory default" if template.preset is None else "saved"
    return _result(print_template_payload(template), document_type,
                   f"Print template for {document_type} ({source}).")


def _save(ctx, args):
    template = print_templates.save_print_template(ctx.user, args["document_type"],
                                                   args["config"])
    return _result(print_template_payload(template), args["document_type"],
                   f"Saved print template for {args['document_type']}.")


def _reset(ctx, args):
    print_templates.reset_print_template(ctx.user, args["document_type"])
    template = print_templates.get_print_template(ctx.user, args["document_type"])
    return _result(print_template_payload(template), args["document_type"],
                   f"Reset print template for {args['document_type']} to the factory default.")


TOOLS = (
    erp_tool(
        "print_template_get",
        "Get the user's print layout for a document type (their saved one, or the factory "
        "default), or the factory default itself.",
        risk=Risk.READ,
        uses=("print_templates.get_print_template", "print_templates.get_factory_print_template"),
        handler=_get,
        properties={"document_type": DOCUMENT_TYPE,
                    "factory": {"type": "boolean", "description": "Get the factory default."}},
        required=("document_type",),
    ),
    erp_tool(
        "print_template_save",
        "Save the user's print layout for a document type. Get the current config first and "
        "send it back changed; the whole config is validated.",
        risk=Risk.WRITE, uses=("print_templates.save_print_template",), handler=_save,
        properties={"document_type": DOCUMENT_TYPE,
                    "config": {"type": "object", "description": "The full template config."}},
        required=("document_type", "config"),
    ),
    erp_tool(
        "print_template_reset",
        "Discard the user's saved print layout for a document type and return to the "
        "factory default.",
        risk=Risk.DESTRUCTIVE,
        uses=("print_templates.reset_print_template", "print_templates.get_print_template"),
        handler=_reset,
        properties={"document_type": DOCUMENT_TYPE}, required=("document_type",),
    ),
)
