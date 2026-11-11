"""Customer and customer action tools (SPEC 8.3).

A customer action's ref points at its customer, labelled with the action title.
"""

from backend.payloads.common import customer_brief
from backend.payloads.customers import customer_action_payload, customer_profile_payload
from backend.services import customers

from agent.tools.base import ObjectRef, Risk

from ._adapter import (PAGE_ARG, deleted_result, erp_tool, id_arg, page_result, record_ref,
                       record_result, text_arg, to_wire)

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


def _ref(customer):
    return record_ref("customer", customer.id, customer.name)


def _action_result(customer_id, action, verb):
    ref = ObjectRef("customer", customer_id, action.title, f"/customers/{customer_id}/")
    return record_result(customer_action_payload(action), ref=ref,
                         summary=f'{verb} action "{action.title}" for customer {customer_id}.')


def _plural(count, noun):
    return f"{count} {noun}" + ("" if count == 1 else "s")


def _search(ctx, args):
    page = customers.list_customers(search=args.get("search", "").strip(),
                                    ordering=args.get("ordering", "name"),
                                    page=args.get("page", 1))
    return page_result(page, customer_brief, kind="customer", noun="customer")


def _get(ctx, args):
    profile = customers.get_customer_profile(args["customer_id"])
    payload = customer_profile_payload(profile)
    summary = (f'Customer "{profile.customer.name}": '
               f'{_plural(profile.stats["total_documents"], "document")}, '
               f'{_plural(profile.stats["open_actions"], "open action")}.')
    return record_result(payload, ref=_ref(profile.customer), summary=summary)


def _create(ctx, args):
    customer = customers.create_customer(to_wire(args))
    return record_result(customer_brief(customer), ref=_ref(customer),
                         summary=f'Created customer "{customer.name}".')


def _update(ctx, args):
    customer = customers.update_customer(
        args["customer_id"], to_wire(args, exclude=("customer_id",)), partial=True)
    return record_result(customer_brief(customer), ref=_ref(customer),
                         summary=f'Updated customer "{customer.name}".')


def _delete(ctx, args):
    ref = _ref(customers.get_customer(args["customer_id"]))
    customers.delete_customer(args["customer_id"])
    return deleted_result(ref, f'Deleted customer "{ref.label}".')


def _action_create(ctx, args):
    action = customers.create_customer_action(
        args["customer_id"], to_wire(args, exclude=("customer_id",)))
    return _action_result(args["customer_id"], action, "Created")


def _action_update(ctx, args):
    action = customers.update_customer_action(
        args["customer_id"], args["action_id"],
        to_wire(args, exclude=("customer_id", "action_id")))
    return _action_result(args["customer_id"], action, "Updated")


def _action_delete(ctx, args):
    customers.delete_customer_action(args["customer_id"], args["action_id"])
    ref = ObjectRef("customer", args["customer_id"], str(args["action_id"]),
                    f"/customers/{args['customer_id']}/")
    return deleted_result(ref, f"Deleted action {args['action_id']} of customer "
                               f"{args['customer_id']}.", kind="customer_action")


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
        "Delete a customer permanently, together with all of the customer's follow-up "
        "actions. Refused while quotes, sales orders or invoices belong to the customer.",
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
