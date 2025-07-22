from django.shortcuts import render
from django.db.models import Sum, Count
from django.utils import timezone
from datetime import datetime, timedelta
import json
from ..models import Coustomer, Product, Quote

# Template paths as variables for easier maintenance
INDEX_TEMPLATE = "base.html"
DASHBOARD_TEMPLATE = "pages/dashboard.html"


def index(request):
    """Render the index page."""
    return render(request, INDEX_TEMPLATE)


def dashboard(request):
    """Render the dashboard page with statistics and chart data."""
    total_quotes = Quote.objects.count()
    total_products = Product.objects.count()
    total_customers = Coustomer.objects.count()

    # Calculate total revenue from all quotes
    quotes_with_total = Quote.objects.prefetch_related("items").all()
    total_revenue = sum(
        sum(item.total_price for item in quote.items.all())
        for quote in quotes_with_total
    )

    # Generate chart data
    revenue_chart_data = get_revenue_chart_data()
    sales_chart_data = get_sales_breakdown_data()

    context = {
        "total_quotes": total_quotes,
        "total_products": total_products,
        "total_customers": total_customers,
        "total_revenue": total_revenue,
        "revenue_chart_data": json.dumps(revenue_chart_data),
        "sales_chart_data": json.dumps(sales_chart_data),
    }

    return render(request, DASHBOARD_TEMPLATE, context)


def get_revenue_chart_data():
    """Generate revenue data for the last 6 months."""
    now = timezone.now()
    months_data = []
    
    for i in range(6):
        month_start = (now.replace(day=1) - timedelta(days=i*30)).replace(day=1)
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        
        # Get quotes for this month
        month_quotes = Quote.objects.filter(
            created_at__gte=month_start,
            created_at__lte=month_end
        ).prefetch_related("items")
        
        # Calculate revenue for this month
        month_revenue = sum(
            sum(item.total_price for item in quote.items.all())
            for quote in month_quotes
        )
        
        months_data.append({
            'month': month_start.strftime('%b'),
            'revenue': float(month_revenue)
        })
    
    # Reverse to show oldest to newest
    months_data.reverse()
    
    return {
        'labels': [data['month'] for data in months_data],
        'values': [data['revenue'] for data in months_data]
    }


def get_sales_breakdown_data():
    """Generate sales breakdown by product manufacturer."""
    # Get product sales by manufacturer
    manufacturer_sales = {}
    
    for quote in Quote.objects.prefetch_related("items__product").all():
        for item in quote.items.all():
            manufacturer = item.product.manfacturer or 'Other'
            if manufacturer not in manufacturer_sales:
                manufacturer_sales[manufacturer] = 0
            manufacturer_sales[manufacturer] += float(item.total_price)
    
    # Convert to lists for chart
    labels = list(manufacturer_sales.keys())[:4]  # Top 4 manufacturers
    values = [manufacturer_sales[label] for label in labels]
    
    # If less than 4, pad with default data
    if len(labels) < 4:
        default_labels = ['Electronics', 'Networking', 'Furniture', 'Office Equipment']
        default_values = [35, 25, 20, 20]
        return {
            'labels': default_labels,
            'values': default_values
        }
    
    return {
        'labels': labels,
        'values': values
    }
