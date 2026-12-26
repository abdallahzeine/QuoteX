"""Thinking levels shared by the adapters (``models.choices.ThinkingLevel``).

A conversation's level reaches an adapter as ``ModelRequest.params["thinking"]``; an
empty or missing level leaves the model's own default. Each adapter turns a level into
its provider's request field: a reasoning effort, a token budget, or a thinking level.
"""

OFF, LOW, MEDIUM, HIGH = "off", "low", "medium", "high"
REASONING_EFFORTS = ("minimal", LOW, MEDIUM, HIGH, "xhigh", "max")
LEVELS = (OFF, *REASONING_EFFORTS)
EFFORTS = (LOW, MEDIUM, HIGH)
BUDGETS = {LOW: 2048, MEDIUM: 8192, HIGH: 24576}


def requested(params) -> str:
    """The level ``params`` asks for, or "" for the model default."""
    level = (params or {}).get("thinking") or ""
    return level if level in LEVELS else ""


def levels(*, can_disable: bool, efforts=EFFORTS) -> list[str]:
    return ([OFF] if can_disable else []) + [level for level in EFFORTS if level in efforts]


def positive_int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 \
        else None
