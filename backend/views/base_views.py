from django.shortcuts import render
from ..models import Coustomer, Product, Quote

# Template paths as variables for easier maintenance
INDEX_TEMPLATE = "base.html"
DASHBOARD_TEMPLATE = "pages/dashboard.html"


def index(request):
    """Render the index page."""
    return render(request, INDEX_TEMPLATE)


def dashboard(request):
    """Render the dashboard page with statistics."""
    total_quotes = Quote.objects.count()
    total_products = Product.objects.count()
    total_customers = Coustomer.objects.count()

    # Calculate total revenue from all quotes
    quotes_with_total = Quote.objects.prefetch_related("items").all()
    total_revenue = sum(
        sum(item.total_price for item in quote.items.all())
        for quote in quotes_with_total
    )

    context = {
        "total_quotes": total_quotes,
        "total_products": total_products,
        "total_customers": total_customers,
        "total_revenue": total_revenue,
    }

    return render(request, DASHBOARD_TEMPLATE, context)
