"""Provider actions are kept outside HTTP handlers."""
from dataclasses import asdict
from django.utils import timezone
from agent.llm import registry
from agent.llm.base import ProviderError
from agent.security import crypto
from agent.security.redact import redact


def safe_text(text, connection):
    try:
        key = crypto.decrypt(connection.encrypted_api_key)
    except crypto.DecryptionError:
        key = ""
    return redact(str(text).replace(key, '[REDACTED]') if key else str(text))


def check(connection):
    result = registry.build_provider(connection).check()
    connection.last_check_ok = result.ok
    connection.last_check_message = safe_text(result.message, connection)
    connection.last_check_model = result.model or connection.default_model
    connection.last_check_supports_tools = result.supports_tools
    connection.last_checked_at = timezone.now()
    connection.save(update_fields=['last_check_ok','last_check_message','last_check_model',
                                   'last_check_supports_tools','last_checked_at'])
    return {**asdict(result), 'message':connection.last_check_message}


def refresh_models(connection):
    connection.models_cache = [asdict(model) for model in registry.build_provider(connection).list_models()]
    connection.save(update_fields=['models_cache'])
    return connection.models_cache
