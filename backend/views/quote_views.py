from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from datetime import datetime
import math

from ..models import Quote, QuoteItem, Product, Coustomer, Company, Tax

# Template paths as variables for easier maintenance
QUOTE_LIST_TEMPLATE = "pages/quotes.html"
QUOTE_ADD_TEMPLATE = "backend/quotes/add_quote.html"
QUOTE_VIEW_TEMPLATE = "backend/quotes/view_quote.html"
QUOTE_EDIT_TEMPLATE = "backend/quotes/edit_quote.html"
QUOTE_PDF_TEMPLATE = "pdfTemplates/templateQuote.html"


def quote_list(request):
    """Display list of quotes with pagination and filtering."""
    quote_list = Quote.objects.select_related("customer_profile").all()
    
    # Apply filters
    customer_filter = request.GET.get('customer')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    
    if customer_filter:
        quote_list = quote_list.filter(customer_profile__name__icontains=customer_filter)
    
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d').date()
            quote_list = quote_list.filter(quote_date__date__gte=date_from_obj)
        except ValueError:
            pass
    
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d').date()
            quote_list = quote_list.filter(quote_date__date__lte=date_to_obj)
        except ValueError:
            pass
    
    # Order by created_at
    quote_list = quote_list.order_by("-created_at")
    
    # Pagination
    paginator = Paginator(quote_list, 10)  # Default 10 items per page
    page = request.GET.get("page")
    quotes = paginator.get_page(page)
    
    # Get all customers for filter dropdown
    customers = Coustomer.objects.all().order_by('name')
    
    context = {
        "quotes": quotes,
        "customers": customers,
        "current_customer": customer_filter,
        "current_date_from": date_from,
        "current_date_to": date_to,
    }
    
    return render(request, QUOTE_LIST_TEMPLATE, context)


def quote_add(request):
    """Handle quote creation with multiple quote items."""
    if request.method == "POST":
        customer_id = request.POST.get("customer")
        if not customer_id:
            messages.error(request, "Please select a customer")
            return redirect("quote_add")

        try:
            customer = Coustomer.objects.get(id=customer_id)

            # Handle company selection
            company_profile = None
            company_profile_id = request.POST.get("company_profile")
            if company_profile_id:
                try:
                    company_profile = Company.objects.get(
                        id=company_profile_id, is_active=True
                    )
                except Company.DoesNotExist:
                    pass

            # Handle tax selection - only use tax profiles
            tax_profile_id = request.POST.get("tax_profile")

            tax_profile = None
            tax_rate = 0.00

            if tax_profile_id:
                try:
                    tax_profile = Tax.objects.get(id=tax_profile_id, is_active=True)
                    tax_rate = tax_profile.rate
                except Tax.DoesNotExist:
                    pass

            quote = Quote.objects.create(
                customer_profile=customer,
                company_profile=company_profile,
                tax_profile=tax_profile,
                tax_rate=tax_rate,
            )

            product_ids = request.POST.getlist("product")
            unit_prices = request.POST.getlist("unit_price")
            quantities = request.POST.getlist("quantity")

            for i in range(len(product_ids)):
                if product_ids[i] and quantities[i] and unit_prices[i]:
                    product = Product.objects.get(id=product_ids[i])
                    unit_price = float(unit_prices[i])
                    quantity = int(quantities[i])
                    total_price = unit_price * quantity

                    QuoteItem.objects.create(
                        quote=quote,
                        product=product,
                        unit_price=unit_price,
                        quantity=quantity,
                        total_price=total_price,
                    )
            return redirect("quotes")
        except Coustomer.DoesNotExist:
            messages.error(request, "Selected customer not found")
            return redirect("quote_add")

    products = Product.objects.all()
    customers = Coustomer.objects.all()
    companies = Company.objects.filter(is_active=True).order_by("name")
    tax_profiles = Tax.objects.filter(is_active=True).order_by("name")
    manufacturers = (
        Product.objects.values_list("manfacturer", flat=True)
        .distinct()
        .order_by("manfacturer")
    )
    context = {
        "products": products,
        "customers": customers,
        "companies": companies,
        "tax_profiles": tax_profiles,
        "manufacturers": manufacturers,
    }
    return render(request, QUOTE_ADD_TEMPLATE, context)


def quote_delete(request, quote_id):
    """Delete a quote."""
    if request.method == "POST":
        quote = get_object_or_404(Quote, id=quote_id)
        quote.delete()
    return redirect("quotes")


def quote_view(request, quote_id):
    """View a specific quote's details."""
    quote = get_object_or_404(
        Quote.objects.select_related(
            "customer_profile", "company_profile", "tax_profile"
        ).prefetch_related("items__product"),
        id=quote_id,
    )
    return render(request, QUOTE_VIEW_TEMPLATE, {"quote": quote})


def quote_edit(request, quote_id):
    """Handle editing an existing quote."""
    quote = get_object_or_404(
        Quote.objects.select_related(
            "customer_profile", "company_profile", "tax_profile"
        ).prefetch_related("items__product"),
        id=quote_id,
    )

    if request.method == "POST":
        customer_id = request.POST.get("customer")
        if not customer_id:
            messages.error(request, "Please select a customer")
            return redirect("quote_edit", quote_id=quote.id)

        try:
            customer = Coustomer.objects.get(id=customer_id)
            quote.customer_profile = customer

            # Handle company selection
            company_profile_id = request.POST.get("company_profile")
            if company_profile_id:
                try:
                    company = Company.objects.get(id=company_profile_id, is_active=True)
                    quote.company_profile = company
                except Company.DoesNotExist:
                    quote.company_profile = None
            else:
                quote.company_profile = None

            # Handle tax selection - only use tax profiles
            tax_profile_id = request.POST.get("tax_profile")

            if tax_profile_id:
                try:
                    tax_profile = Tax.objects.get(id=tax_profile_id, is_active=True)
                    quote.tax_profile = tax_profile
                    quote.tax_rate = tax_profile.rate
                except Tax.DoesNotExist:
                    quote.tax_profile = None
                    quote.tax_rate = 0.00
            else:
                # No tax profile selected
                quote.tax_profile = None
                quote.tax_rate = 0.00

            quote.save()

            # Delete existing quote items
            quote.items.all().delete()

            product_ids = request.POST.getlist("product")
            unit_prices = request.POST.getlist("unit_price")
            quantities = request.POST.getlist("quantity")

            has_valid_item = False
            for i in range(len(product_ids)):
                if product_ids[i] and quantities[i] and unit_prices[i]:
                    product = Product.objects.get(id=product_ids[i])
                    unit_price = float(unit_prices[i])
                    quantity = int(quantities[i])
                    total_price = unit_price * quantity

                    QuoteItem.objects.create(
                        quote=quote,
                        product=product,
                        unit_price=unit_price,
                        quantity=quantity,
                        total_price=total_price,
                    )
                    has_valid_item = True

            if not has_valid_item:
                messages.error(
                    request, "Please add at least one complete item to the quote."
                )
                return redirect("quote_edit", quote_id=quote.id)

            messages.success(request, "Quote updated successfully.")
            return redirect("quotes")
        except Coustomer.DoesNotExist:
            messages.error(request, "Selected customer not found.")
            return redirect("quote_edit", quote_id=quote.id)
        except Product.DoesNotExist:
            messages.error(request, "One or more products not found.")
            return redirect("quote_edit", quote_id=quote.id)
        except Exception as e:
            messages.error(request, f"An error occurred: {e}")
            return redirect("quote_edit", quote_id=quote.id)

    products = Product.objects.all()
    customers = Coustomer.objects.all()
    companies = Company.objects.filter(is_active=True).order_by("name")
    tax_profiles = Tax.objects.filter(is_active=True).order_by("name")
    manufacturers = (
        Product.objects.values_list("manfacturer", flat=True)
        .distinct()
        .order_by("manfacturer")
    )
    context = {
        "quote": quote,
        "products": products,
        "customers": customers,
        "companies": companies,
        "tax_profiles": tax_profiles,
        "manufacturers": manufacturers,
        "quote_items": quote.items.all(),  # Pass existing quote items
    }
    return render(request, QUOTE_EDIT_TEMPLATE, context)


# Print-related view functions
def quote_pdf(request, quote_id):
    """Redirect to print preview function for browser-based printing."""
    return quote_print_preview(request, quote_id)


def quote_print(request, quote_id):
    """Redirect to print preview function."""
    return quote_print_preview(request, quote_id)


def prepare_quote_pages(quote, items_per_page=9):
    """
    Prepare quote data for multi-page print generation.
    Splits quote items across multiple pages and calculates pagination.
    """
    items = list(quote.items.all())
    total_items = len(items)
    
    if total_items == 0:
        # Handle empty quote
        return [{
            'items': [],
            'page_number': 1,
            'total_pages': 1,
            'is_last_page': True
        }]
    
    total_pages = math.ceil(total_items / items_per_page)
    pages = []
    
    for page_num in range(1, total_pages + 1):
        start_idx = (page_num - 1) * items_per_page
        end_idx = start_idx + items_per_page
        page_items = items[start_idx:end_idx]
        
        # Adjust item numbering to continue across pages
        for i, item in enumerate(page_items):
            item.global_counter = start_idx + i + 1
        
        pages.append({
            'items': page_items,
            'page_number': page_num,
            'total_pages': total_pages,
            'is_last_page': (page_num == total_pages)
        })
    
    return pages


def quote_print_preview(request, quote_id):
    """Generate HTML preview optimized for browser printing and PDF generation."""
    quote = get_object_or_404(Quote, id=quote_id)
    
    # Prepare paginated data
    pages = prepare_quote_pages(quote)
    
    context = {
        'quote': quote,
        'pages': pages,
        'is_preview': True,
        'show_print_button': True,  # Show browser print button
        'request': request,  # Include request for absolute URI building
    }
    
    # Use the same template for consistent formatting
    return render(request, QUOTE_PDF_TEMPLATE, context)


def quote_print_direct(request, quote_id):
    """Generate clean HTML for direct browser printing without UI elements."""
    quote = get_object_or_404(Quote, id=quote_id)
    
    # Prepare paginated data
    pages = prepare_quote_pages(quote)
    
    context = {
        'quote': quote,
        'pages': pages,
        'is_direct_print': True,  # Hide all UI elements for clean printing
        'show_print_button': False,
        'request': request,  # Include request for absolute URI building
    }
    
    # Use the same template but with direct print flag
    return render(request, QUOTE_PDF_TEMPLATE, context)


