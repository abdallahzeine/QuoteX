"""Error text for MCP failures: what went wrong, without any of the server's secrets."""

from agent.models import McpServer
from agent.security import crypto
from agent.security.redact import MASK, redact

MAX_MESSAGE_CHARS = 500
MIN_SECRET_CHARS = 6  # shorter values are no secrets, and replacing them would garble messages


def _leaves(error: BaseException):
    if isinstance(error, BaseExceptionGroup):
        for inner in error.exceptions:
            yield from _leaves(inner)
    else:
        yield error


def describe(error: BaseException) -> str:
    """The error's message; the leaves of an exception group joined, an empty message
    replaced by the class name."""
    texts: list[str] = []
    for leaf in _leaves(error):
        text = str(leaf).strip() or type(leaf).__name__
        if text not in texts:
            texts.append(text)
    return "; ".join(texts)


def secret_values(server: McpServer) -> list[str]:
    """The decrypted environment values and headers of the row, longest first."""
    values: list[str] = []
    for token in (server.encrypted_env, server.encrypted_headers):
        try:
            values.extend(str(value) for value in crypto.decrypt_json(token).values())
        except Exception:  # an unreadable secret has no value to hide
            continue
    return sorted({value for value in values if len(value) >= MIN_SECRET_CHARS}, key=len,
                  reverse=True)


def safe_message(text: str, secrets: list[str]) -> str:
    """``text`` with the row's secrets and anything that looks like a credential masked,
    cut to a storable length."""
    for value in secrets:
        text = text.replace(value, MASK)
    return redact(text)[:MAX_MESSAGE_CHARS]
