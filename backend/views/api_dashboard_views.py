from django.urls import path
from rest_framework.response import Response
from rest_framework.views import APIView

from ..payloads.dashboard import dashboard_payload
from ..services.dashboard import get_dashboard


class DashboardView(APIView):
    def get(self, request):
        return Response(dashboard_payload(get_dashboard()))


urlpatterns = [
    path("api/dashboard/", DashboardView.as_view(), name="api_dashboard"),
]
