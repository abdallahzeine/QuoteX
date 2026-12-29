"""Load an old QuoteX database: see what is in it, then replace the data with it."""

from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..services import data_import
from .api_company_views import _delete_unused_logo


def _refusal(exc):
    """The error answer for a load that changed nothing."""
    body = {"detail": str(exc)}
    code = status.HTTP_400_BAD_REQUEST
    if isinstance(exc, data_import.LoadRunning):
        code = status.HTTP_409_CONFLICT
    elif isinstance(exc, data_import.ReplaceNeeded):
        code = status.HTTP_409_CONFLICT
        body.update(code="replace_needed", live=exc.live)
    return Response(body, status=code)


def _no_database():
    return Response(
        {"detail": "Choose the database file first."},
        status=status.HTTP_400_BAD_REQUEST,
    )


class DataImportPreviewView(APIView):
    def post(self, request):
        upload = request.FILES.get("database")
        if upload is None:
            return _no_database()
        try:
            return Response(data_import.preview(upload))
        except data_import.DataImportError as exc:
            return _refusal(exc)


class DataImportView(APIView):
    def post(self, request):
        upload = request.FILES.get("database")
        if upload is None:
            return _no_database()
        try:
            result = data_import.load(
                upload,
                logos=request.FILES.getlist("logos"),
                owner=request.user,
                replace=request.data.get("replace") == "true",
            )
        except data_import.DataImportError as exc:
            response = _refusal(exc)
            if response.status_code == status.HTTP_400_BAD_REQUEST:
                response.data["detail"] += " Nothing was changed."
            return response
        for name in result.pop("old_logos"):
            _delete_unused_logo(name)
        return Response(result)


urlpatterns = [
    path(
        "api/data-import/preview/",
        DataImportPreviewView.as_view(),
        name="api_data_import_preview",
    ),
    path("api/data-import/", DataImportView.as_view(), name="api_data_import"),
]
