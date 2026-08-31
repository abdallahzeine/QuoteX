from calendar import monthrange
from datetime import datetime
from decimal import Decimal

from django.db.models import DecimalField, F, Sum
from django.db.models.functions import Coalesce
from django.urls import path
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Coustomer, Product, Quote, QuoteItem


def _num(value):
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def get_revenue_chart_data():
    """Revenue for the last 6 calendar months (item subtotals)."""
    now = timezone.now()
    months = []
    for i in range(5, -1, -1):
        year = now.year
        month = now.month - i
        while month <= 0:
            month += 12
            year -= 1
        months.append((year, month))

    labels = []
    values = []
    for year, month in months:
        start = timezone.make_aware(datetime(year, month, 1))
        last_day = monthrange(year, month)[1]
        end = timezone.make_aware(datetime(year, month, last_day, 23, 59, 59))
        month_revenue = (
            QuoteItem.objects.filter(
                quote__created_at__gte=start, quote__created_at__lte=end
            ).aggregate(
                total=Coalesce(Sum("total_price"), 0, output_field=DecimalField())
            )["total"]
            or 0
        )
        labels.append(start.strftime("%b"))
        values.append(float(month_revenue))

    return {"labels": labels, "values": values}


def get_sales_breakdown_data():
    """Sales breakdown by product manufacturer (top 4 real values only)."""
    rows = (
        QuoteItem.objects.values(manufacturer=F("product__manfacturer"))
        .annotate(
            total=Coalesce(Sum("total_price"), 0, output_field=DecimalField())
        )
        .order_by("-total")[:4]
    )

    labels = []
    values = []
    for row in rows:
        name = (row["manufacturer"] or "").strip() or "Other"
        labels.append(name)
        values.append(float(row["total"] or 0))

    if not labels:
        return {"labels": ["No sales yet"], "values": [0]}

    return {"labels": labels, "values": values}


class DashboardView(APIView):
    def get(self, request):
        total_revenue = (
            QuoteItem.objects.aggregate(
                total=Coalesce(Sum("total_price"), 0, output_field=DecimalField())
            )["total"]
            or 0
        )
        return Response(
            {
                "total_quotes": Quote.objects.count(),
                "total_products": Product.objects.count(),
                "total_customers": Coustomer.objects.count(),
                "total_revenue": _num(total_revenue),
                "revenue_chart": get_revenue_chart_data(),
                "sales_chart": get_sales_breakdown_data(),
                "last_updated": timezone.now().isoformat(),
            }
        )


urlpatterns = [
    path("api/dashboard/", DashboardView.as_view(), name="api_dashboard"),
]
