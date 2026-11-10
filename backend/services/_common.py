import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Generic, TypeVar

from django.core.paginator import Paginator

from .errors import NotFound, RuleViolation, ValidationFailed


T = TypeVar("T")


@dataclass(frozen=True)
class Page(Generic[T]):
    items: tuple[T, ...]
    count: int
    page: int
    num_pages: int
    page_size: int
    has_next: bool
    has_previous: bool
    start_index: int
    end_index: int


def paginate(queryset, page, page_size):
    paginator = Paginator(queryset, page_size)
    result = paginator.get_page(page)
    return Page(
        items=tuple(result),
        count=paginator.count,
        page=result.number,
        num_pages=paginator.num_pages,
        page_size=page_size,
        has_next=result.has_next(),
        has_previous=result.has_previous(),
        start_index=result.start_index(),
        end_index=result.end_index(),
    )


def require_mapping(data):
    if not isinstance(data, Mapping):
        raise RuleViolation("Request body must be a JSON object.")
    return data


def get_or_not_found(queryset_or_model, **lookup):
    """Return the row matching integer ``lookup`` values, or raise NotFound.

    Any non-int value (a string, bool, float, list or None) is treated as an unknown id,
    as HTTP's ``<int:>`` routes do.
    """
    source = getattr(queryset_or_model, "_default_manager", queryset_or_model)
    if any(type(value) is not int for value in lookup.values()):
        raise NotFound(source.model.__name__)
    try:
        return source.get(**lookup)
    except source.model.DoesNotExist:
        raise NotFound(source.model.__name__) from None


def to_limit(limit):
    """Return a selector result limit: None (no limit) or a non-negative int."""
    if limit is None or (type(limit) is int and limit >= 0):
        return limit
    raise ValidationFailed({"limit": ["Enter a non-negative integer."]})


def with_active_default(data, instance):
    data = require_mapping(data)
    # Indexing a QueryDict selects the submitted field value, not its value list.
    values = {field: data[field] for field in data}
    values.setdefault("is_active", instance.is_active if instance is not None else True)
    return values


def form_errors(form):
    return {
        field: list(dict.fromkeys(str(error) for error in errors))
        for field, errors in form.errors.items()
    }


def to_money(value, field):
    try:
        amount = Decimal(str(value))
        if amount.is_finite():
            return amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        pass
    raise ValidationFailed({field: ["Enter a finite monetary amount."]})


def to_positive_int(value, field):
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
        try:
            value = int(value)
        except ValueError:
            pass
    if type(value) is int and value > 0:
        return value
    raise ValidationFailed({field: ["Enter a positive integer."]})


def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
