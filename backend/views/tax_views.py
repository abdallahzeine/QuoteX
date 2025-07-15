from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator

from ..froms import tax_form
from ..models import Tax

# Template paths as variables for easier maintenance
TAX_LIST_TEMPLATE = "pages/taxes.html"


def tax_list(request):
    """Display list of tax profiles with pagination."""
    tax_list = Tax.objects.all().order_by("-is_active", "name")
    paginator = Paginator(tax_list, 10)
    page = request.GET.get("page")
    taxes = paginator.get_page(page)
    return render(request, TAX_LIST_TEMPLATE, {"taxes": taxes})


def tax_add(request):
    """Handle adding a new tax profile."""
    if request.method == "POST":
        form = tax_form(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Tax profile added successfully.")
            return redirect("tax_list")
        else:
            messages.error(request, "Please correct the errors below.")
    return redirect("tax_list")


def tax_edit(request, tax_id):
    """Handle editing a tax profile."""
    tax = get_object_or_404(Tax, id=tax_id)
    if request.method == "POST":
        form = tax_form(request.POST, instance=tax)
        if form.is_valid():
            form.save()
            messages.success(request, "Tax profile updated successfully.")
            return redirect("tax_list")
        else:
            messages.error(request, "Please correct the errors below.")
    return redirect("tax_list")


def tax_delete(request, tax_id):
    """Delete a tax profile."""
    if request.method == "POST":
        tax = get_object_or_404(Tax, id=tax_id)
        tax.delete()
        messages.success(request, "Tax profile deleted successfully.")
    else:
        messages.error(
            request,
            "Invalid request method. Tax profile deletion requires POST request.",
        )
    return redirect("tax_list")


def tax_toggle_active(request, tax_id):
    """Toggle active status of a tax profile."""
    if request.method == "POST":
        tax = get_object_or_404(Tax, id=tax_id)
        tax.is_active = not tax.is_active
        tax.save()
        status = "activated" if tax.is_active else "deactivated"
        messages.success(request, f"Tax profile {status} successfully.")
    return redirect("tax_list")
