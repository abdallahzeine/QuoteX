from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Q
from django.core.paginator import Paginator

from ..froms import customer_form
from ..models import Coustomer

# Template paths as variables for easier maintenance
CUSTOMER_LIST_TEMPLATE = "pages/customers.html"
CUSTOMER_SEARCH_RESULTS_TEMPLATE = "partials/customer_search_results.html"


def customer_list(request):
    """Display list of customers with pagination."""
    customer_list = Coustomer.objects.all().order_by("name")
    paginator = Paginator(customer_list, 8)
    page = request.GET.get("page")
    customers = paginator.get_page(page)
    return render(request, CUSTOMER_LIST_TEMPLATE, {"customers": customers})


def customer_add(request):
    """Handle adding a new customer."""
    if request.method == "POST":
        form = customer_form(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Customer added successfully.")
            return redirect("customer_list")
    return redirect("customer_list")


def customer_delete(request, customer_id):
    """Delete a customer."""
    if request.method == "POST":
        customer = get_object_or_404(Coustomer, id=customer_id)
        customer.delete()
        messages.success(request, "Customer deleted successfully.")
    else:
        messages.error(
            request, "Invalid request method. Customer deletion requires POST request."
        )
    return redirect("customer_list")


def search_customers(request):
    """AJAX view for searching customers."""
    search_term = request.GET.get("search", "")
    if search_term:
        customers = Coustomer.objects.filter(
            Q(name__icontains=search_term)
            | Q(phone__icontains=search_term)
        )[:10]
    else:
        customers = Coustomer.objects.all()[:10]
    context = {"customers": customers}
    if request.htmx:
        return render(request, CUSTOMER_SEARCH_RESULTS_TEMPLATE, context)
    return render(request, CUSTOMER_SEARCH_RESULTS_TEMPLATE, context)
