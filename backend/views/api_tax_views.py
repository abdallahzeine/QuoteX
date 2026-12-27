from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..forms import tax_form, with_current_values
from ..models import Tax

PAGE_SIZE = 10


def _tax_payload(tax):
    return {
        "id": tax.id,
        "name": tax.name,
        "rate": str(tax.rate),
        "percentage": float(tax.get_percentage()),
        "description": tax.description or "",
        "is_active": tax.is_active,
        "created_at": tax.created_at.isoformat(),
    }


def _form_errors(form):
    return {k: [str(e) for e in errs] for k, errs in form.errors.items()}


def _new_tax_data(request):
    """Normalize JSON body for Django ModelForm (checkbox-friendly)."""
    data = dict(request.data)
    if "is_active" not in data:
        data["is_active"] = False
    return data


class TaxListCreateView(APIView):
    def get(self, request):
        qs = Tax.objects.all().order_by("-is_active", "name")
        q = (request.GET.get("q") or request.GET.get("search") or "").strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q) | Q(description__icontains=q)
            )
        paginator = Paginator(qs, PAGE_SIZE)
        page_num = request.GET.get("page") or 1
        page = paginator.get_page(page_num)
        return Response(
            {
                "results": [_tax_payload(t) for t in page],
                "count": paginator.count,
                "page": page.number,
                "num_pages": paginator.num_pages,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "start_index": page.start_index() if paginator.count else 0,
                "end_index": page.end_index() if paginator.count else 0,
            }
        )

    def post(self, request):
        form = tax_form(_new_tax_data(request))
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        tax = form.save()
        return Response(_tax_payload(tax), status=status.HTTP_201_CREATED)


class TaxDetailView(APIView):
    def put(self, request, tax_id):
        tax = get_object_or_404(Tax, id=tax_id)
        form = tax_form(with_current_values(tax_form, tax, request.data), instance=tax)
        if not form.is_valid():
            return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)
        tax = form.save()
        return Response(_tax_payload(tax))

    def patch(self, request, tax_id):
        return self.put(request, tax_id)

    def delete(self, request, tax_id):
        tax = get_object_or_404(Tax, id=tax_id)
        used = tax.quotes.count()
        if used:
            return Response(
                {
                    "detail": (
                        f'Cannot delete tax profile "{tax.name}" because it is used '
                        f"on {used} quote{'' if used == 1 else 's'}. Pause it instead "
                        "to stop offering it on new quotes."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        tax.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaxToggleView(APIView):
    def post(self, request, tax_id):
        tax = get_object_or_404(Tax, id=tax_id)
        tax.is_active = not tax.is_active
        tax.save(update_fields=["is_active", "updated_at"])
        return Response(_tax_payload(tax))


# Integration agent: include these under the project urlconf.
urlpatterns = [
    path("api/taxes/", TaxListCreateView.as_view(), name="api_tax_list"),
    path("api/taxes/<int:tax_id>/", TaxDetailView.as_view(), name="api_tax_detail"),
    path(
        "api/taxes/<int:tax_id>/toggle/",
        TaxToggleView.as_view(),
        name="api_tax_toggle",
    ),
]
