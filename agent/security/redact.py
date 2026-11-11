"""Secret patterns for logs and memory (SPEC 11.5, 14).

``contains_secret`` is the memory-save guard. ``redact`` masks secrets in text.
``redact_mapping`` masks values under sensitive keys and redacts every string inside.
``mask_values`` masks every value (MCP environment values and headers).
``get_logger`` returns an ``agent.*`` logger whose records are redacted before output.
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


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.msg))
        if record.args:
            args = record.args if isinstance(record.args, tuple) else (record.args,)
            record.args = tuple(redact(arg) if isinstance(arg, str) else arg for arg in args)
        return True


def get_logger(name: str) -> logging.Logger:
    """``agent.<name>`` with a RedactFilter attached once."""
    logger = logging.getLogger(f"agent.{name}")
    if not any(isinstance(item, RedactFilter) for item in logger.filters):
        logger.addFilter(RedactFilter())
    return logger
