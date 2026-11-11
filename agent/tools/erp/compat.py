"""Service API version check (SPEC 16.1).

It lives under ``tools/erp/`` because only this package may import ``backend``.
``backend.services`` loads its domain modules lazily, so this import touches no models.
"""

from django.core.exceptions import ImproperlyConfigured

import agent


def available_service_api() -> int:
    from backend import services

    return services.SERVICE_API_VERSION


def check_service_api() -> None:
    """Raise ImproperlyConfigured when the app's service API differs from the required one."""
    required = agent.REQUIRES_SERVICE_API
    available = available_service_api()
    if available != required:
        raise ImproperlyConfigured(
            f"The agent module {agent.__version__} requires service API {required}, "
            f"but backend.services provides version {available}. "
            "Install an agent module built for this version of QuoteX."
        )
