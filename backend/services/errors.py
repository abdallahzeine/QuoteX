"""Expected business failures without a dependency on the calling adapter."""

# Raised as a RuleViolation when a write receives something other than a mapping.
NOT_A_JSON_OBJECT = "Request body must be a JSON object."


class ServiceError(Exception):
    def __init__(self, message, *, extra=None):
        super().__init__(message)
        self.message = message
        self.extra = dict(extra or {})


class ValidationFailed(ServiceError):
    def __init__(self, errors, *, message=None):
        super().__init__(message or "Validation failed.")
        self.errors = errors
        self.include_message = message is not None


class NotFound(ServiceError):
    def __init__(self, model_name):
        super().__init__(f"No {model_name} matches the given query.")
        self.model_name = model_name


class RuleViolation(ServiceError):
    pass


class Conflict(RuleViolation):
    def __init__(self, message, *, code, extra=None):
        super().__init__(message, extra=extra)
        self.code = code
