"""Print template tools (SPEC 8.3). Contract stub: the declarations are final, the
handlers are not written yet. Follow ``taxes.py``.

Templates are per user: handlers pass ``ctx.user`` as the service's ``user``. Ref:
``ObjectRef("print_template", document_type, label, "/settings/print-templates/")``.
Payload: ``payloads.print_templates.print_template_payload``.
"""

from agent.tools.base import Risk

from ._adapter import erp_tool

DOCUMENT_TYPE = {"type": "string", "enum": ["quote", "sales_order", "delivery_note", "invoice"],
                 "description": "Which document's print layout."}


def _get(ctx, args):
    """``factory`` false (default): ``print_templates.get_print_template(ctx.user,
    document_type)`` (saved or factory default); true:
    ``get_factory_print_template(document_type)`` (a config dict, returned as
    ``{"document_type", "config", "is_factory": True}``)."""
    raise NotImplementedError


def _save(ctx, args):
    """``print_templates.save_print_template(ctx.user, document_type, config)``; invalid
    configs are ValidationFailed with the validator's errors."""
    raise NotImplementedError


def _reset(ctx, args):
    """``print_templates.reset_print_template(ctx.user, document_type)``; returns the
    factory template now in effect."""
    raise NotImplementedError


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
        risk=Risk.DESTRUCTIVE, uses=("print_templates.reset_print_template",), handler=_reset,
        properties={"document_type": DOCUMENT_TYPE}, required=("document_type",),
    ),
)
