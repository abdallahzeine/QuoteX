def dashboard_payload(dashboard):
    return {
        "total_quotes": dashboard.total_quotes,
        "total_products": dashboard.total_products,
        "total_customers": dashboard.total_customers,
        "total_revenue": dashboard.total_revenue,
        "revenue_chart": dashboard.revenue_chart,
        "sales_chart": dashboard.sales_chart,
        "last_updated": dashboard.last_updated.isoformat(),
    }
