"""Customer and customer action tools (SPEC 8.3). Contract stub: the declarations are
final, the handlers are not written yet. Follow ``taxes.py``.

Refs: ``record_ref("customer", id, name)``; an action's ref is the customer's ref with the
action title as label (``ObjectRef("customer", customer_id, title, "/customers/<id>/")``).
Payloads: ``payloads.common.customer_brief`` (list rows, create, update),
``payloads.customers.customer_profile_payload`` (get), ``customer_action_payload``.
"""

from agent.tools.base import Risk

from ._adapter import PAGE_ARG, erp_tool, id_arg, text_arg

CUSTOMER_ID = id_arg("customer")
ACTION_ID = id_arg("customer action")
NAME_ARG = text_arg("Customer name.", max_length=100)
PHONE_ARG = text_arg("Phone number.", max_length=15)
ACTION_FIELDS = {
    "title": text_arg("What to do.", max_length=200),
    "note": text_arg("Details."),
    # null clears the date (the service merges omitted fields, and None empties this one).
    "due_date": {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}],
                 "description": "Due date as YYYY-MM-DD, or null to remove it."},
    "done": {"type": "boolean", "description": "Whether the action is completed."},
}


def _search(ctx, args):
    """``customers.list_customers(search, ordering, page)``; ``page_result(page,
    customer_brief, kind="customer", noun="customer")``."""
    raise NotImplementedError


def _get(ctx, args):
    """``customers.get_customer_profile(customer_id)``; ``customer_profile_payload``;
    summary names the customer and counts documents and open actions."""
    raise NotImplementedError


def _create(ctx, args):
    """``customers.create_customer(to_wire(args))``; ``customer_brief``."""
    raise NotImplementedError


def _update(ctx, args):
    """``customers.update_customer(customer_id, data, partial=True)`` (the service merges
    omitted fields); ``customer_brief``."""
    raise NotImplementedError


def _delete(ctx, args):
    """``customers.get_customer`` for the label, then ``customers.delete_customer``;
    ``deleted_result``. Refused while quotes, sales orders or invoices use the customer."""
    raise NotImplementedError


def _action_create(ctx, args):
    """``customers.create_customer_action(customer_id, data)``; ``customer_action_payload``."""
    raise NotImplementedError


def _action_update(ctx, args):
    """``customers.update_customer_action(customer_id, action_id, data)`` (partial merge
    in the service); ``customer_action_payload``."""
    raise NotImplementedError


def _action_delete(ctx, args):
    """``customers.delete_customer_action(customer_id, action_id)``; ``deleted_result``
    with kind "customer_action" (label: the action id)."""
    raise NotImplementedError


TOOLS = (
    erp_tool(
        "customer_search",
        "Search customers by name or phone, 8 per page. Returns a page envelope; each "
        "result has id, name and phone.",
        risk=Risk.READ, uses=("customers.list_customers",), handler=_search,
        properties={"search": text_arg("Text to look for in the name or phone."),
                    "ordering": {"type": "string",
                                 "enum": ["name", "-name", "phone", "-phone", "id", "-id"],
                                 "description": "Sort order; a leading - reverses it."},
                    "page": PAGE_ARG},
    ),
    erp_tool(
        "customer_get",
        "Get one customer's profile: details, statistics, documents (quotes, sales orders, "
        "delivery notes, invoices) and follow-up actions.",
        risk=Risk.READ, uses=("customers.get_customer_profile",), handler=_get,
        properties={"customer_id": CUSTOMER_ID}, required=("customer_id",),
    ),
    erp_tool(
        "customer_create",
        "Create a customer. Search first to avoid duplicates. Returns the new customer.",
        risk=Risk.WRITE, uses=("customers.create_customer",), handler=_create,
        properties={"name": NAME_ARG, "phone": PHONE_ARG}, required=("name",),
    ),
    erp_tool(
        "customer_update",
        "Change a customer's name or phone. Give only the fields to change.",
        risk=Risk.WRITE, uses=("customers.update_customer",), handler=_update,
        properties={"customer_id": CUSTOMER_ID, "name": NAME_ARG, "phone": PHONE_ARG},
        required=("customer_id",), min_properties=2,
    ),
    erp_tool(
        "customer_delete",
        "Delete a customer permanently. Refused while quotes, sales orders or invoices "
        "belong to the customer.",
        risk=Risk.DESTRUCTIVE, uses=("customers.get_customer", "customers.delete_customer"),
        handler=_delete, properties={"customer_id": CUSTOMER_ID}, required=("customer_id",),
    ),
    erp_tool(
        "customer_action_create",
        "Add a follow-up action (a task) to a customer.",
        risk=Risk.WRITE, uses=("customers.create_customer_action",), handler=_action_create,
        properties={"customer_id": CUSTOMER_ID, **ACTION_FIELDS},
        required=("customer_id", "title"),
    ),
    erp_tool(
        "customer_action_update",
        "Change a customer's action, for example mark it done. Give only the fields to "
        "change.",
        risk=Risk.WRITE, uses=("customers.update_customer_action",), handler=_action_update,
        properties={"customer_id": CUSTOMER_ID, "action_id": ACTION_ID, **ACTION_FIELDS},
        required=("customer_id", "action_id"), min_properties=3,
    ),
    erp_tool(
        "customer_action_delete",
        "Delete a customer's action permanently.",
        risk=Risk.DESTRUCTIVE, uses=("customers.delete_customer_action",),
        handler=_action_delete,
        properties={"customer_id": CUSTOMER_ID, "action_id": ACTION_ID},
        required=("customer_id", "action_id"),
    ),
)
