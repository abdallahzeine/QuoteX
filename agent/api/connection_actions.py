"""Provider actions are kept outside HTTP handlers."""
from dataclasses import asdict
from django.utils import timezone
from agent.llm import registry
from agent.security import crypto
from . import provider_metadata as safety


def safe_text(text, connection):
    try:
        key = crypto.decrypt(connection.encrypted_api_key)
    except crypto.DecryptionError:
        return str(crypto.DecryptionError())
    return safety.clean(str(text), key)


def check(connection):
    key = crypto.decrypt(connection.encrypted_api_key)
    result = asdict(registry.build_provider(connection).check())
    model = safety.identifier(result.get('model') or connection.default_model, key)
    result = safety.metadata(result, key)
    result['model'] = model
    if not model:
        result['ok'], result['supports_tools'] = False, None
    connection.last_check_ok = result['ok']
    connection.last_check_message = result['message']
    connection.last_check_model = model
    connection.last_check_supports_tools = result['supports_tools']
    connection.last_checked_at = timezone.now()
    connection.save(update_fields=['last_check_ok','last_check_message','last_check_model',
                                   'last_check_supports_tools','last_checked_at'])
    return result


def refresh_models(connection):
    key = crypto.decrypt(connection.encrypted_api_key)
    rows = [asdict(model) for model in registry.build_provider(connection).list_models()]
    connection.models_cache = safety.models(rows, key)
    connection.save(update_fields=['models_cache'])
    return connection.models_cache
