"""Provider metadata cleaning, shared by action writes and legacy cache reads."""
from agent.security import crypto
from agent.security.redact import MASK, redact
from .payloads import sanitize


def clean(value, key):
    if isinstance(value, dict):
        return {clean(str(k), key): clean(v, key) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v, key) for v in value]
    if isinstance(value, str):
        return redact(value.replace(key, MASK) if key else value)
    return value


def metadata(value, key):
    return sanitize(clean(value, key))


def identifier(value, key):
    return value if isinstance(value, str) and clean(value, key) == value else ''


def models(rows, key):
    return [metadata(row, key) for row in rows
            if isinstance(row, dict) and identifier(row.get('id'), key)]


def read_metadata(connection):
    try:
        key = crypto.decrypt(connection.encrypted_api_key)
    except crypto.DecryptionError:
        return {'models_cache': [], 'last_check_message': str(crypto.DecryptionError()),
                'last_check_model': '', 'last_check_ok': None, 'last_check_supports_tools': None}
    return {'models_cache': models(connection.models_cache, key),
            'last_check_message': clean(connection.last_check_message, key),
            'last_check_model': identifier(connection.last_check_model, key)}
