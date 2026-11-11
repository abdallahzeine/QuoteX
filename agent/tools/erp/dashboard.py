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
        "Get the dashboard. total_quotes, total_products and total_customers are record "
        "counts. total_revenue is the sum of every quote line total (quantity times unit "
        "price) before tax, over all quotes in any status; it is not invoiced or paid income. "
        "revenue_chart gives the same line-total sum for each of the last 6 calendar months "
        "(labels are month abbreviations, a quote counts in the month it was created). "
        "sales_chart gives the same sum for the top 4 product manufacturers across all quotes "
        "(products without a manufacturer count as Other), or the single label No sales yet "
        "when there are no quote lines. last_updated is when the figures were computed.",
        risk=Risk.READ, uses=("dashboard.get_dashboard",), handler=_get,
    ),
)
