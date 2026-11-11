"""Secret patterns for logs and memory (SPEC 11.5, 14).

``contains_secret`` is the memory-save guard. ``redact`` masks secrets in text.
``redact_mapping`` masks values under sensitive keys and redacts every string inside.
``mask_values`` masks every value (MCP environment values and headers).
``get_logger`` returns an ``agent.*`` logger whose records are redacted before output.

Logging: ``install()`` (called by ``AgentConfig.ready`` and ``get_logger``) wraps the log
record factory so that every record of the ``agent`` logger or any ``agent.*`` child is
redacted when it is created, before any filter, handler or formatter sees it, whoever made
the logger. A redacted record has its message fully formatted (arguments of any type,
including a mapping), ``args`` None, the exception and its traceback in ``exc_text``
(``exc_info`` None) and ``stack_info``, each passed through ``redact``.
"""

import logging
import re
from typing import Any

MASK = "[REDACTED]"

# Whole-match secrets: the entire match is replaced.
_TOKEN_PATTERNS = (
    r"\bsk-[A-Za-z0-9_\-]{16,}",
    r"\bgh[pousr]_[A-Za-z0-9]{30,}",
    r"\bgithub_pat_[A-Za-z0-9_]{20,}",
    r"\bxox[abposr]-[A-Za-z0-9\-]{10,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bAIza[0-9A-Za-z_\-]{35}",
    r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
)
# Labelled secrets: only the value after the label is replaced.
_LABELLED_PATTERNS = (
    r"(?i)(\bbearer\s+)[A-Za-z0-9._~+/=\-]{12,}",
    r"(?i)(\b(?:api[_\-]?key|secret|client[_\-]?secret|token|access[_\-]?token|auth[_\-]?token"
    r"|password|passwd|pwd|access[_\-]?key)\b[\"']?\s*[:=]\s*[\"']?)[^\s\"',;]{4,}",
)
TOKEN_RE = tuple(re.compile(pattern) for pattern in _TOKEN_PATTERNS)
LABELLED_RE = tuple(re.compile(pattern) for pattern in _LABELLED_PATTERNS)
SENSITIVE_KEY_RE = re.compile(
    r"(?i)(authorization|api[_\-]?key|apikey|secret|token|password|passwd|cookie|credential)"
)


def contains_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in TOKEN_RE + LABELLED_RE)


def redact(text: str) -> str:
    for pattern in TOKEN_RE:
        text = pattern.sub(MASK, text)
    for pattern in LABELLED_RE:
        text = pattern.sub(lambda match: match.group(1) + MASK, text)
    return text


def redact_mapping(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: MASK if SENSITIVE_KEY_RE.search(str(key)) else redact_mapping(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_mapping(item) for item in value]
    if isinstance(value, str):
        return redact(value)
    return value


def mask_values(mapping: dict) -> dict:
    return {key: MASK for key in mapping}


LOGGER_ROOT = "agent"
_REDACTED_FLAG = "_agent_redacted"
_traceback_formatter = logging.Formatter()


def redact_record(record: logging.LogRecord) -> logging.LogRecord:
    """Redact ``record`` in place (see the module docstring). Safe to call twice."""
    if getattr(record, _REDACTED_FLAG, False):
        return record
    try:
        message = record.getMessage()
    except Exception:  # a broken format string must not hide the content from redaction
        message = f"{record.msg} {record.args!r}"
    record.msg, record.args = redact(message), None
    if record.exc_info:
        record.exc_text = _traceback_formatter.formatException(record.exc_info)
        record.exc_info = None
    if record.exc_text:
        record.exc_text = redact(record.exc_text)
    if record.stack_info:
        record.stack_info = redact(record.stack_info)
    setattr(record, _REDACTED_FLAG, True)
    return record


def is_agent_logger(name: str) -> bool:
    return name == LOGGER_ROOT or name.startswith(LOGGER_ROOT + ".")


def install() -> None:
    """Wrap the current log record factory once so agent records are redacted at birth."""
    current = logging.getLogRecordFactory()
    if getattr(current, _REDACTED_FLAG, False):
        return

    def factory(*args, **kwargs):
        record = current(*args, **kwargs)
        return redact_record(record) if is_agent_logger(record.name) else record

    setattr(factory, _REDACTED_FLAG, True)
    logging.setLogRecordFactory(factory)


class RedactFilter(logging.Filter):
    """Redacts records that reach it; a second line of defence if another library
    replaced the record factory without chaining it."""

    def filter(self, record: logging.LogRecord) -> bool:
        redact_record(record)
        return True


def get_logger(name: str) -> logging.Logger:
    """``agent.<name>`` with a RedactFilter attached once; also ensures ``install()``."""
    install()
    logger = logging.getLogger(f"{LOGGER_ROOT}.{name}")
    if not any(isinstance(item, RedactFilter) for item in logger.filters):
        logger.addFilter(RedactFilter())
    return logger
