from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.payloads.common import customer_brief, page_envelope
from backend.payloads.customers import customer_action_payload, customer_profile_payload
from backend.services import customers


class CustomerListCreateView(APIView):
    def get(self, request):
        search = (request.query_params.get("search") or "").strip()
        ordering = request.query_params.get("ordering") or "name"
        page = request.query_params.get("page") or 1
        results = customers.list_customers(search=search, ordering=ordering, page=page)
        return Response(page_envelope(results, customer_brief))

    def post(self, request):
        customer = customers.create_customer(request.data)
        return Response(customer_brief(customer), status=status.HTTP_201_CREATED)


class CustomerDetailView(APIView):
    def put(self, request, customer_id):
        customer = customers.update_customer(customer_id, request.data)
        return Response(customer_brief(customer))

    def patch(self, request, customer_id):
        customer = customers.update_customer(customer_id, request.data, partial=True)
        return Response(customer_brief(customer))

    def delete(self, request, customer_id):
        customers.delete_customer(customer_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerProfileView(APIView):
    def get(self, request, customer_id):
        return Response(customer_profile_payload(customers.get_customer_profile(customer_id)))


class CustomerActionListCreateView(APIView):
    def get(self, request, customer_id):
        actions = customers.list_customer_actions(customer_id)
        return Response({"results": [customer_action_payload(action) for action in actions]})

    def post(self, request, customer_id):
        action = customers.create_customer_action(customer_id, request.data)
        return Response(customer_action_payload(action), status=status.HTTP_201_CREATED)


class CustomerActionDetailView(APIView):
    def patch(self, request, customer_id, action_id):
        action = customers.update_customer_action(customer_id, action_id, request.data)
        return Response(customer_action_payload(action))

    def delete(self, request, customer_id, action_id):
        customers.delete_customer_action(customer_id, action_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


urlpatterns = [
    path("api/customers/", CustomerListCreateView.as_view(), name="api_customer_list"),
    path(
        "api/customers/<int:customer_id>/profile/",
        CustomerProfileView.as_view(),
        name="api_customer_profile",
    ),
    path(
        "api/customers/<int:customer_id>/actions/",
        CustomerActionListCreateView.as_view(),
        name="api_customer_actions",
    ),
    path(
        "api/customers/<int:customer_id>/actions/<int:action_id>/",
        CustomerActionDetailView.as_view(),
        name="api_customer_action_detail",
    ),
    path(
        "api/customers/<int:customer_id>/",
        CustomerDetailView.as_view(),
        name="api_customer_detail",
    ),
]
