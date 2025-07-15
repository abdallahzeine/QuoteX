from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Q

from ..froms import company_form
from ..models import Company

# Template paths as variables for easier maintenance
COMPANIES_LIST_TEMPLATE = "pages/companies.html"
COMPANIES_GRID_TEMPLATE = "partials/companies_grid.html"
COMPANY_FORM_TEMPLATE = "backend/companies/company_form.html"
ADD_COMPANY_TEMPLATE = "backend/companies/company_form.html"  
EDIT_COMPANY_TEMPLATE = "backend/companies/company_form.html"  
COMPANY_SEARCH_RESULTS_TEMPLATE = "partials/company_search_results.html"


def companies(request):
    """List all companies with search and filter functionality."""
    search_query = request.GET.get("q", "")
    status_filter = request.GET.get("status_filter", "")

    companies = Company.objects.all()

    # Apply search filter
    if search_query:
        companies = companies.filter(
            Q(name__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(tax_code__icontains=search_query)
            | Q(commercial_registration__icontains=search_query)
            | Q(city__icontains=search_query)
            | Q(country__icontains=search_query)
            | Q(phone__icontains=search_query)
        )

    # Apply status filter
    if status_filter == "active":
        companies = companies.filter(is_active=True)
    elif status_filter == "inactive":
        companies = companies.filter(is_active=False)

    companies = companies.order_by("-is_active", "name")

    context = {
        "companies": companies,
        "search_query": search_query,
        "status_filter": status_filter,
    }

    # Return only the grid for HTMX requests
    if request.htmx:
        return render(request, COMPANIES_GRID_TEMPLATE, context)

    return render(request, COMPANIES_LIST_TEMPLATE, context)


def company_add(request):
    """Add a new company."""
    if request.method == "POST":
        form = company_form(request.POST, request.FILES)
        if form.is_valid():
            company = form.save()
            if request.htmx:
                # Return updated companies list for HTMX
                companies = Company.objects.all().order_by("-id")
                search_query = request.GET.get("q", "").strip()
                status_filter = request.GET.get("status_filter", "")

                if search_query:
                    companies = companies.filter(
                        Q(name__icontains=search_query)
                        | Q(email__icontains=search_query)
                        | Q(city__icontains=search_query)
                        | Q(country__icontains=search_query)
                    )

                if status_filter == "active":
                    companies = companies.filter(is_active=True)
                elif status_filter == "inactive":
                    companies = companies.filter(is_active=False)

                return render(
                    request,
                    COMPANIES_GRID_TEMPLATE,
                    {
                        "companies": companies,
                        "search_query": search_query,
                        "status_filter": status_filter,
                    },
                )
            else:
                messages.success(
                    request, f'Company "{company.name}" created successfully.'
                )
                return redirect("companies")
        else:
            if request.htmx:
                return render(request, COMPANY_FORM_TEMPLATE, {"form": form})
            else:
                messages.error(request, "Please correct the errors below.")
    else:
        form = company_form()

    if request.htmx:
        return render(request, COMPANY_FORM_TEMPLATE, {"form": form})

    context = {"form": form}
    return render(request, ADD_COMPANY_TEMPLATE, context)


def company_edit(request, company_id):
    """Edit an existing company."""
    company = get_object_or_404(Company, id=company_id)

    if request.method == "POST":
        form = company_form(request.POST, request.FILES, instance=company)
        if form.is_valid():
            company = form.save()
            if request.htmx:
                # Return updated companies list for HTMX
                companies = Company.objects.all().order_by("-id")
                search_query = request.GET.get("q", "").strip()
                status_filter = request.GET.get("status_filter", "")

                if search_query:
                    companies = companies.filter(
                        Q(name__icontains=search_query)
                        | Q(email__icontains=search_query)
                        | Q(city__icontains=search_query)
                        | Q(country__icontains=search_query)
                    )

                if status_filter == "active":
                    companies = companies.filter(is_active=True)
                elif status_filter == "inactive":
                    companies = companies.filter(is_active=False)

                return render(
                    request,
                    COMPANIES_GRID_TEMPLATE,
                    {
                        "companies": companies,
                        "search_query": search_query,
                        "status_filter": status_filter,
                    },
                )
            else:
                messages.success(
                    request, f'Company "{company.name}" updated successfully.'
                )
                return redirect("companies")
        else:
            if request.htmx:
                return render(
                    request,
                    COMPANY_FORM_TEMPLATE,
                    {"form": form, "company": company},
                )
            else:
                messages.error(request, "Please correct the errors below.")
    else:
        form = company_form(instance=company)

    if request.htmx:
        return render(
            request, COMPANY_FORM_TEMPLATE, {"form": form, "company": company}
        )

    context = {"form": form, "company": company}
    return render(request, EDIT_COMPANY_TEMPLATE, context)


def company_delete(request, company_id):
    """Delete a company."""
    if request.method == "POST":
        company = get_object_or_404(Company, id=company_id)
        company_name = company.name

        # Check if company has quotes
        if company.quotes.exists():
            if request.htmx:
                messages.error(
                    request,
                    f'Cannot delete company "{company_name}" because it has associated quotes.',
                )
                companies = Company.objects.all().order_by("-id")
                search_query = request.GET.get("q", "").strip()
                status_filter = request.GET.get("status_filter", "")

                if search_query:
                    companies = companies.filter(
                        Q(name__icontains=search_query)
                        | Q(email__icontains=search_query)
                        | Q(city__icontains=search_query)
                        | Q(country__icontains=search_query)
                    )

                if status_filter == "active":
                    companies = companies.filter(is_active=True)
                elif status_filter == "inactive":
                    companies = companies.filter(is_active=False)

                return render(
                    request,
                    COMPANIES_GRID_TEMPLATE,
                    {
                        "companies": companies,
                        "search_query": search_query,
                        "status_filter": status_filter,
                    },
                )
            else:
                messages.error(
                    request,
                    f'Cannot delete company "{company_name}" because it has associated quotes.',
                )
        else:
            company.delete()
            if request.htmx:
                # Return updated companies list for HTMX
                companies = Company.objects.all().order_by("-id")
                search_query = request.GET.get("q", "").strip()
                status_filter = request.GET.get("status_filter", "")

                if search_query:
                    companies = companies.filter(
                        Q(name__icontains=search_query)
                        | Q(email__icontains=search_query)
                        | Q(city__icontains=search_query)
                        | Q(country__icontains=search_query)
                    )

                if status_filter == "active":
                    companies = companies.filter(is_active=True)
                elif status_filter == "inactive":
                    companies = companies.filter(is_active=False)

                return render(
                    request,
                    COMPANIES_GRID_TEMPLATE,
                    {
                        "companies": companies,
                        "search_query": search_query,
                        "status_filter": status_filter,
                    },
                )
            else:
                messages.success(
                    request, f'Company "{company_name}" deleted successfully.'
                )
    else:
        if request.htmx:
            messages.error(
                request,
                "Invalid request method. Company deletion requires POST request.",
            )
        else:
            messages.error(
                request,
                "Invalid request method. Company deletion requires POST request.",
            )

    return redirect("companies")


def search_companies(request):
    """Search companies for selection in quotes."""
    query = request.GET.get("q", "").strip()

    # Get active companies first
    companies = Company.objects.filter(is_active=True).order_by("name")

    if query:
        companies = companies.filter(
            Q(name__icontains=query)
            | Q(email__icontains=query)
            | Q(city__icontains=query)
            | Q(country__icontains=query)
            | Q(tax_code__icontains=query)
        )

    # Limit results for performance
    companies = companies[:20]

    context = {"companies": companies, "search_query": query}

    return render(request, COMPANY_SEARCH_RESULTS_TEMPLATE, context)
