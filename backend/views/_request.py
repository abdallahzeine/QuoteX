"""Request-reading helpers shared by the DRF adapters.

Unpacking a request is adapter work, so it lives here rather than in a private service
module. Failures raise the public service errors, which ``backend.api_errors`` maps to
the existing HTTP responses.
"""

from collections.abc import Mapping

from backend.services.errors import NOT_A_JSON_OBJECT, RuleViolation


def request_object(request):
    """Return the parsed request body, which must be a JSON object."""
    data = request.data
    if not isinstance(data, Mapping):
        raise RuleViolation(NOT_A_JSON_OBJECT)
    return data


def required_query_param(request, name):
    """Return a non-empty query parameter, or refuse the request."""
    value = request.query_params.get(name)
    if not value:
        raise RuleViolation(f"{name} query parameter is required.")
    return value
