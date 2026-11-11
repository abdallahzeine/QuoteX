"""The dashboard tool (SPEC 8.3). Contract stub: the declaration is final, the handler is
not written yet. Follow ``taxes.py``.
"""

from agent.tools.base import Risk

from ._adapter import erp_tool


def _get(ctx, args):
    """``dashboard.get_dashboard()``; ``payloads.dashboard.dashboard_payload``; ref
    ``record_ref("dashboard", 0, "Dashboard")``; summary gives the three totals."""
    raise NotImplementedError


TOOLS = (
    erp_tool(
        "dashboard_get",
        "Get the dashboard: totals of quotes, products and customers, total revenue, and "
        "revenue and sales by month.",
        risk=Risk.READ, uses=("dashboard.get_dashboard",), handler=_get,
    ),
)
