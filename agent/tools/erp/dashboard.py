"""The dashboard tool (SPEC 8.3)."""

from backend.payloads.dashboard import dashboard_payload
from backend.services import dashboard

from agent.tools.base import Risk

from ._adapter import erp_tool, record_ref, record_result


def _get(ctx, args):
    data = dashboard.get_dashboard()
    summary = (f"Dashboard: {data.total_quotes} quotes, {data.total_products} products, "
               f"{data.total_customers} customers, revenue {data.total_revenue:.2f}.")
    return record_result(dashboard_payload(data), ref=record_ref("dashboard", 0, "Dashboard"),
                         summary=summary)


TOOLS = (
    erp_tool(
        "dashboard_get",
        "Get the dashboard: totals of quotes, products and customers, total revenue, and "
        "revenue and sales by month.",
        risk=Risk.READ, uses=("dashboard.get_dashboard",), handler=_get,
    ),
)
