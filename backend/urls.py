from django.urls import include, path

from .views import (
    api_ai_settings_views,
    api_company_views,
    api_customer_views,
    api_delivery_note_views,
    api_print_preset_views,
    api_product_import_views,
    api_product_views,
    api_quote_views,
    api_tax_views,
)
from .views.api_auth_views import LoginView, LogoutView, MeView, SetupView

urlpatterns = [
    path("api/auth/setup/", SetupView.as_view(), name="api_setup"),
    path("api/auth/login/", LoginView.as_view(), name="api_login"),
    path("api/auth/logout/", LogoutView.as_view(), name="api_logout"),
    path("api/auth/me/", MeView.as_view(), name="api_me"),
    path("", include(api_tax_views.urlpatterns)),
    path("", include(api_customer_views.urlpatterns)),
    path("", include(api_company_views.urlpatterns)),
    path("", include(api_product_import_views.urlpatterns)),
    path("", include(api_product_views.urlpatterns)),
    path("", include(api_quote_views.urlpatterns)),
    path("", include(api_delivery_note_views.urlpatterns)),
    path("", include(api_ai_settings_views.urlpatterns)),
    path("", include(api_print_preset_views.urlpatterns)),
]
