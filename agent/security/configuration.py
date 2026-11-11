"""Credential detection for unencrypted configuration, including legacy read shielding.

Opaque secrets are recognized by their credential context, not by entropy. Header and
auth containers belong on encrypted surfaces; ordinary provider options remain usable.
"""
import re
from urllib.parse import parse_qsl, unquote, urlsplit
from agent.security.redact import contains_secret, MASK

_CONTEXT = re.compile(r'(?i)(?:^|_)(auth|authentication|headers?|env|key|pwd|accesskey)(?:$|_)')
_OPTION = re.compile(r'(?i)(?:^|\s)(?:--?)([^\s=]+)')


def credential_name(name):
    name = re.sub(r'([a-z])([A-Z])', lambda m: m[1] + '_' + m[2], str(name)).replace('-', '_')
    return bool(re.search(r'(?i)(authorization|api_?key|secret|(?:^|_)(?:token|password|passwd|cookie|credential)(?:$|_))', name) or _CONTEXT.search(name))


def credential_url(value):
    try:
        parts = urlsplit(value)
        return (parts.username is not None or parts.password is not None or
                any(credential_name(k) for k, _ in parse_qsl(parts.query, keep_blank_values=True)) or
                any(credential_name(k) for k, _ in parse_qsl(parts.fragment, keep_blank_values=True)))
    except ValueError:
        return True  # malformed URLs are not safe to echo


def unsafe(value):
    if isinstance(value, dict):
        # Both nestedauth containers and name/value header records.
        return any(credential_name(k) or
                   (k in ('name', 'key') and isinstance(v, str) and credential_name(v)) or
                   unsafe(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        named_pair = len(value) == 2 and isinstance(value[0], str) and credential_name(value[0])
        user_credentials = any(v in ('-u', '--user') and isinstance(value[i+1], str)
                               and ':' in value[i+1]
                               for i, v in enumerate(value[:-1]) if isinstance(v, str))
        return named_pair or user_credentials or any(unsafe(v) for v in value)
    if isinstance(value, str):
        decoded = unquote(value)
        return (contains_secret(decoded) or
                bool(re.search(r'(?:^|\s)(?:-u|--user)(?:=|\s*)[^\s:]+:[^\s]+', decoded)) or
                any(credential_name(m.group(1)) or m.group(0).strip().startswith('-H')
                    for m in _OPTION.finditer(decoded)) or
                ('://' in decoded and credential_url(decoded)))
    return False


def shield(value):
    """Hide unsafe legacy fields without changing their persisted configuration."""
    return MASK if unsafe(value) else value
