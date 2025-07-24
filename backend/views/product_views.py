from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Q
from django.core.paginator import Paginator
from django.http import JsonResponse

import csv
import io
import json

from ..froms import product_form
from ..models import Product
from ..services.ocr import OCRProcessor

# Template paths as variables for easier maintenance
PRODUCT_LIST_TEMPLATE = "pages/products.html"
PRODUCT_ADD_TEMPLATE = "backend/products/add_product.html"
PRODUCT_VIEW_TEMPLATE = "backend/products/view_product.html"
PRODUCT_EDIT_TEMPLATE = "backend/products/edit_product.html"
PRODUCT_SEARCH_RESULTS_TEMPLATE = "partials/product_search_results.html"
OCR_PRODUCT_FORM_TEMPLATE = "backend/products/ocr_product_form.html"


def product_list(request):
    """Display list of products with pagination and real-time search."""
    search_query = request.GET.get('search', '')
    
    # Apply search filter if query provided
    if search_query:
        product_list = Product.objects.filter(
            Q(name__icontains=search_query) | 
            Q(manfacturer__icontains=search_query) | 
            Q(model_number__icontains=search_query)
        ).order_by("name")
    else:
        product_list = Product.objects.all().order_by("name")
    
    paginator = Paginator(product_list, 10)  # 10 products per page
    page = request.GET.get("page")
    products = paginator.get_page(page)
    
    context = {
        "products": products,
        "search_query": search_query,
    }
    
    # If HTMX request, return only the table content
    if request.htmx:
        return render(request, "partials/product_table.html", context)
    
    return render(request, PRODUCT_LIST_TEMPLATE, context)


def product_add(request):
    """Handle adding a new product."""
    if request.method == "POST":
        form = product_form(request.POST)
        if form.is_valid():
            form.save()
            return redirect("products")
    return render(request, PRODUCT_ADD_TEMPLATE)


def product_view(request, product_id):
    """Display product details."""
    product = get_object_or_404(Product, id=product_id)
    return render(request, PRODUCT_VIEW_TEMPLATE, {"product": product})


def product_edit(request, product_id):
    """Handle editing an existing product."""
    product = get_object_or_404(Product, id=product_id)
    if request.method == "POST":
        form = product_form(request.POST, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, "Product updated successfully.")
            if request.htmx:
                # Return an empty response with success status for HTMX
                from django.http import HttpResponse
                return HttpResponse(status=200)
            return redirect("products")
        # If form has errors and it's an HTMX request, return the form with errors
        elif request.htmx:
            return render(request, PRODUCT_EDIT_TEMPLATE, {"form": form, "product": product})
    else:
        form = product_form(instance=product)
    
    # Handle HTMX requests for modal content
    if request.htmx:
        return render(request, PRODUCT_EDIT_TEMPLATE, {"form": form, "product": product})
    
    return render(request, PRODUCT_EDIT_TEMPLATE, {"form": form, "product": product})


def product_delete(request, product_id):
    """Delete a product."""
    if request.method == "POST":
        product = get_object_or_404(Product, id=product_id)
        product.delete()
        messages.success(request, "Product deleted successfully.")
    else:
        messages.error(
            request, "Invalid request method. Product deletion requires POST request."
        )
    return redirect("products")


def search_products(request):
    """AJAX view for searching products."""
    search_term = request.GET.get("search", "")
    manufacturer = request.GET.get("manufacturer", "")

    print(f"Search products called - search: '{search_term}', manufacturer: '{manufacturer}'")

    products_query = Product.objects.all()
    if search_term:
        products_query = products_query.filter(
            Q(name__icontains=search_term) | Q(model_number__icontains=search_term)
        )
    if manufacturer:
        products_query = products_query.filter(manfacturer=manufacturer)

    products = products_query[:10]  # Limit to 10 results
    print(f"Found {products.count()} products")
    
    context = {
        'products': products,
    }
    return render(request, 'partials/product_search_results.html', context)


def ocr_extract_products(request):
    """Handle OCR file upload and extract product data."""
    if request.method == "POST":
        uploaded_file = request.FILES.get("ocr_file")

        if not uploaded_file:
            messages.error(request, "Please select a file to upload.")
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': 'Please select a file to upload.'}, status=400)
            return redirect("products")

        try:
            # Initialize OCR service
            ocr_service = OCRProcessor()
            
            # Read file bytes
            file_bytes = uploaded_file.read()
            
            # Extract product information from the uploaded file
            csv_result = ocr_service.extract_text_from_bytes(file_bytes, uploaded_file.name)
            
            print(f"OCR Result received: {len(csv_result)} characters")
            print(f"First 300 chars: {csv_result[:300]}")

            # Debug: Check if we got a valid CSV response
            if not csv_result or not csv_result.strip():
                error_msg = "OCR processing failed - no text extracted from document."
                messages.error(request, error_msg)
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'error': error_msg}, status=400)
                return redirect("products")

            # Parse CSV result
            try:
                csv_reader = csv.DictReader(io.StringIO(csv_result))
                extracted_products = []

                for row in csv_reader:
                    print(f"Processing CSV row: {row}")
                    # Clean and validate data
                    name = row.get("name", "").strip()
                    description = row.get("description", "").strip()
                    selling_price = row.get("selling_price", "").strip()
                    model_number = row.get("model_number", "").strip()
                    manufacturer = row.get("manufacturer", "").strip()

                    print(f"Extracted - Name: {name}, Description: {description}, Price: {selling_price}, Model: {model_number}, Manufacturer: {manufacturer}")

                    if name:  # Only include products with names
                        # Clean selling price
                        try:
                            price_value = (
                                float(selling_price.replace(",", ""))
                                if selling_price
                                else 0.0
                            )
                        except (ValueError, AttributeError):
                            price_value = 0.0

                        extracted_products.append(
                            {
                                "name": name,
                                "description": description if description else name,
                                "selling_price": price_value,
                                "model_number": model_number,
                                "manufacturer": manufacturer,
                            }
                        )

                print(f"Successfully extracted {len(extracted_products)} products")
                
            except Exception as csv_error:
                print(f"CSV parsing error: {csv_error}")
                error_msg = f"Error parsing OCR results: {csv_error}"
                messages.error(request, error_msg)
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'error': error_msg}, status=400)
                return redirect("products")

            if extracted_products:
                # Store in session for form pre-filling
                request.session["ocr_products"] = extracted_products
                print(f"Stored {len(extracted_products)} products in session")
                success_msg = f"Successfully extracted {len(extracted_products)} products from the document."
                messages.success(request, success_msg)
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': True, 
                        'message': success_msg,
                        'redirect': '/products/ocr/form/'
                    })
                return redirect("ocr_product_form")
            else:
                print("No products found in extraction")
                warning_msg = "No products were found in the uploaded document."
                messages.warning(request, warning_msg)
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'error': warning_msg}, status=400)
                return redirect("products")
            
        except Exception as e:
            print(f"OCR processing error: {e}")
            import traceback
            traceback.print_exc()
            error_msg = f"Error processing file: {str(e)}"
            messages.error(request, error_msg)
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': error_msg}, status=500)
            return redirect("products")

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'Invalid request method'}, status=405)
    return redirect("products")


def ocr_product_form(request):
    """Display form to complete product data from OCR results."""
    print("OCR product form view called")
    extracted_products = request.session.get("ocr_products", [])
    print(f"Found {len(extracted_products)} products in session")

    if not extracted_products:
        print("No OCR products found in session")
        messages.error(request, "No OCR data found. Please upload a document first.")
        return redirect("products")

    if request.method == "POST":
        created_count = 0
        skipped_count = 0

        for i, product_data in enumerate(extracted_products):
            # Check if user wants to save this product
            save_product = request.POST.get(f"save_product_{i}")
            if save_product == "on":
                # Get form data for this product
                name = request.POST.get(f"name_{i}", product_data["name"]).strip()
                description = request.POST.get(
                    f"description_{i}", product_data["description"]
                ).strip()
                selling_price = request.POST.get(
                    f"selling_price_{i}", str(product_data["selling_price"])
                )
                cost_price = request.POST.get(f"cost_price_{i}", "0")
                model_number = request.POST.get(
                    f"model_number_{i}", product_data.get("model_number", "")
                ).strip()
                manufacturer = request.POST.get(f"manufacturer_{i}", "").strip()
                manufacturer_custom = request.POST.get(
                    f"manufacturer_{i}_custom", ""
                ).strip()

                # Handle manufacturer selection
                if manufacturer:
                    final_manufacturer = manufacturer
                elif manufacturer_custom:
                    final_manufacturer = manufacturer_custom
                else:
                    final_manufacturer = product_data.get("manufacturer", "")

                if name:  # Only save if name is provided
                    try:
                        # Clean selling price
                        try:
                            price_value = (
                                float(selling_price.replace(",", ""))
                                if selling_price
                                else 0.0
                            )
                        except (ValueError, AttributeError):
                            price_value = 0.0

                        # Clean cost price
                        try:
                            cost_value = (
                                float(cost_price.replace(",", ""))
                                if cost_price
                                else 0.0
                            )
                        except (ValueError, AttributeError):
                            cost_value = 0.0

                        # Create the product
                        Product.objects.create(
                            name=name,
                            description=description if description else name,
                            selling_price=price_value,
                            cost_price=cost_value,
                            model_number=model_number,
                            manfacturer=final_manufacturer,
                        )

                        created_count += 1

                    except Exception as e:
                        print(f"Error creating product {name}: {e}")
                        skipped_count += 1
                else:
                    skipped_count += 1

        # Clear session data
        if "ocr_products" in request.session:
            del request.session["ocr_products"]

        if created_count > 0:
            messages.success(request, f"Successfully created {created_count} products.")
        if skipped_count > 0:
            messages.warning(
                request,
                f"Skipped {skipped_count} products (duplicates or invalid data).",
            )

        return redirect("products")

    # Get unique manufacturers for dropdown
    manufacturers = Product.objects.values_list("manfacturer", flat=True).distinct()
    manufacturers = [m for m in manufacturers if m]  # Filter out empty values

    context = {
        "extracted_products": extracted_products,
        "manufacturers": manufacturers,
    }
    return render(request, OCR_PRODUCT_FORM_TEMPLATE, context)


def product_bulk_delete(request):
    """Handle bulk deletion of products."""
    if request.method == "POST":
        product_ids = request.POST.getlist("selected_products")
        if product_ids:
            Product.objects.filter(id__in=product_ids).delete()
            messages.success(
                request, f"Successfully deleted {len(product_ids)} products."
            )
        else:
            messages.warning(request, "No products selected for deletion.")
    return redirect("products")
