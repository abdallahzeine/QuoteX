from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler, set_rollback

from backend.services.errors import Conflict, NotFound, RuleViolation, ValidationFailed


def exception_handler(exc, context):
    if isinstance(exc, ValidationFailed):
        body = exc.errors
        if exc.include_message:
            body = {"detail": exc.message, "errors": exc.errors}
        code = status.HTTP_400_BAD_REQUEST
    elif isinstance(exc, Conflict):
        body = {"detail": exc.message, "code": exc.code, **exc.extra}
        code = status.HTTP_409_CONFLICT
    elif isinstance(exc, NotFound):
        body = {"detail": exc.message}
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, RuleViolation):
        body = {"detail": exc.message, **exc.extra}
        code = status.HTTP_400_BAD_REQUEST
    else:
        return drf_exception_handler(exc, context)
    set_rollback()
    return Response(body, status=code)
