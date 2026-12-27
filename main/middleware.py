from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone


class BrowserTimeZoneMiddleware:
    """Count days as the browser's PC does (date filters), falling back to
    TIME_ZONE. Times are still stored in UTC."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        name = request.headers.get("X-Time-Zone")
        try:
            if name:
                timezone.activate(ZoneInfo(name))
        # Unknown, malformed, or the name of a folder of zones ("Europe").
        except (ZoneInfoNotFoundError, ValueError, OSError):
            pass
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
