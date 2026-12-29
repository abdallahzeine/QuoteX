"""Strict validation for user-owned print preset configurations."""

import re
from copy import deepcopy

from .schema import (
    CONFIG_VERSION,
    CURRENCY_MAX_LEN,
    CUSTOM_BLOCK_CONTENT_MAX_LEN,
    CUSTOM_BLOCK_MAX_COUNT,
    CUSTOM_BLOCK_PLACEMENTS,
    CUSTOM_BLOCK_TITLE_MAX_LEN,
    DOCUMENT_TYPES,
    DUE_DAYS_MAX,
    FIELD_IDS,
    FOOTER_TEXT_MAX_LEN,
    LABEL_MAX_LEN,
    SECTION_IDS,
    SIGNATURE_LABEL_MAX_COUNT,
    STYLE_CHOICES,
    STYLE_KEYS,
    TERMS_TEXT_MAX_LEN,
    TOP_LEVEL_KEYS,
    WATERMARK_MAX_LEN,
    printed,
)


class ConfigValidationError(ValueError):
    """Raised by API helpers when a config does not satisfy the schema."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


# Keep this check deliberately conservative.  The renderer escapes values, but
# refusing markup server-side protects any future consumer that might render a
# stored configuration in a less defensive context.
_FORBIDDEN_TEXT_PATTERNS = (
    re.compile(r"[<>]"),
    re.compile(r"javascript\s*:", re.IGNORECASE),
    re.compile(r"on\w+\s*=", re.IGNORECASE),
    re.compile(r"<\s*script", re.IGNORECASE),
    re.compile(r"<\s*style", re.IGNORECASE),
    re.compile(r"url\s*\(", re.IGNORECASE),
    re.compile(r"</"),
)


def _contains_forbidden_markup(value):
    return any(pattern.search(value) for pattern in _FORBIDDEN_TEXT_PATTERNS)


def _validate_text(errors, value, path, max_length, *, allow_null=False):
    if value is None and allow_null:
        return
    if not isinstance(value, str):
        errors.append(f"{path} must be a string" + (" or null" if allow_null else ""))
        return
    if len(value) > max_length:
        errors.append(f"{path} exceeds maximum length of {max_length}")
    if _contains_forbidden_markup(value):
        errors.append(f"{path} contains forbidden markup")


def _validate_bool(errors, value, path):
    if type(value) is not bool:
        errors.append(f"{path} must be a boolean")


def _unknown_keys(errors, value, allowed, path):
    for key in value:
        if key not in allowed:
            errors.append(f"{path} contains unknown key: {key}")


_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _validate_style(errors, style):
    if not isinstance(style, dict):
        errors.append("style must be an object")
        return
    _unknown_keys(errors, style, set(STYLE_KEYS), "style")
    for key in STYLE_KEYS:
        if key not in style:
            errors.append(f"style.{key} is required")

    for key, choices in STYLE_CHOICES.items():
        if key in style and style[key] not in choices:
            errors.append(f"style.{key} must be one of: " + ", ".join(choices))

    accent = style.get("accent_color")
    if accent is not None and not (
        isinstance(accent, str) and _HEX_COLOR.fullmatch(accent)
    ):
        errors.append("style.accent_color must be a #rrggbb colour or null")

    if "running_header" in style:
        _validate_bool(errors, style["running_header"], "style.running_header")


def _validate_document_options(errors, config, keys):
    _validate_style(errors, config.get("style"))
    if "currency" in keys:
        _validate_text(errors, config.get("currency"), "currency", CURRENCY_MAX_LEN)

    due_days = config.get("due_days")
    if due_days is not None and not (
        type(due_days) is int and 0 <= due_days <= DUE_DAYS_MAX
    ):
        errors.append(f"due_days must be an integer from 0 to {DUE_DAYS_MAX}, or null")

    _validate_text(errors, config.get("terms_text"), "terms_text", TERMS_TEXT_MAX_LEN)
    _validate_text(errors, config.get("footer_text"), "footer_text", FOOTER_TEXT_MAX_LEN)
    _validate_text(errors, config.get("watermark"), "watermark", WATERMARK_MAX_LEN)

    labels = config.get("signature_labels")
    if not isinstance(labels, list) or not 1 <= len(labels) <= SIGNATURE_LABEL_MAX_COUNT:
        errors.append(
            f"signature_labels must be a list of 1 to {SIGNATURE_LABEL_MAX_COUNT} texts"
        )
        return
    for index, label in enumerate(labels):
        _validate_text(errors, label, f"signature_labels[{index}]", LABEL_MAX_LEN)

    line = config.get("receiver_line")
    if "receiver_line" in keys and not (type(line) is int and 0 <= line < len(labels)):
        errors.append("receiver_line must be the number of one of the signature lines")


def validate_config(config: dict, document_type: str) -> list[str]:
    """Return human-readable schema errors, or an empty list when valid.

    Validation is intentionally side-effect free.  In particular, optional
    custom-block order values are *accepted* when absent but the submitted
    dictionary is not rewritten.
    """

    errors = []
    if not isinstance(config, dict):
        return ["config must be an object"]

    keys = printed(TOP_LEVEL_KEYS, document_type)
    section_ids = printed(SECTION_IDS, document_type)
    field_ids = printed(FIELD_IDS, document_type)
    placements = printed(CUSTOM_BLOCK_PLACEMENTS, document_type)

    _unknown_keys(errors, config, set(keys), "config")
    for key in keys:
        if key not in config:
            errors.append(f"config is missing required key: {key}")

    if document_type not in DOCUMENT_TYPES:
        errors.append(f"document_type is invalid: {document_type}")

    version = config.get("version")
    if type(version) is not int or version != CONFIG_VERSION:
        errors.append(f"version must equal {CONFIG_VERSION}")

    config_document_type = config.get("document_type")
    if not isinstance(config_document_type, str):
        errors.append("document_type must be a string")
    elif config_document_type not in DOCUMENT_TYPES:
        errors.append(f"document_type is invalid: {config_document_type}")
    elif config_document_type != document_type:
        errors.append("document_type does not match the requested document type")

    _validate_text(errors, config.get("title"), "title", LABEL_MAX_LEN)
    _validate_text(errors, config.get("number_label"), "number_label", LABEL_MAX_LEN)

    sections = config.get("sections")
    if not isinstance(sections, list):
        errors.append("sections must be a list")
    else:
        seen_sections = set()
        allowed_section_keys = {"id", "visible", "label"}
        for index, section in enumerate(sections):
            path = f"sections[{index}]"
            if not isinstance(section, dict):
                errors.append(f"{path} must be an object")
                continue
            _unknown_keys(errors, section, allowed_section_keys, path)
            if "id" not in section:
                errors.append(f"{path}.id is required")
            else:
                section_id = section["id"]
                if section_id not in section_ids:
                    errors.append(f"{path}.id is invalid: {section_id}")
                elif section_id in seen_sections:
                    errors.append(f"{path}.id is duplicated: {section_id}")
                else:
                    seen_sections.add(section_id)
            if "visible" not in section:
                errors.append(f"{path}.visible is required")
            else:
                _validate_bool(errors, section["visible"], f"{path}.visible")
            if "label" in section:
                _validate_text(
                    errors,
                    section["label"],
                    f"{path}.label",
                    LABEL_MAX_LEN,
                    allow_null=True,
                )
        for section_id in section_ids:
            if section_id not in seen_sections:
                errors.append(f"sections is missing: {section_id}")

    fields = config.get("fields")
    if not isinstance(fields, dict):
        errors.append("fields must be an object")
    else:
        allowed_field_keys = {"visible", "label"}
        for field_id in field_ids:
            if field_id not in fields:
                errors.append(f"fields is missing: {field_id}")
        for field_id, field in fields.items():
            path = f"fields[{field_id!r}]"
            if field_id not in field_ids:
                errors.append(f"{path} is an unknown field id")
            if not isinstance(field, dict):
                errors.append(f"{path} must be an object")
                continue
            _unknown_keys(errors, field, allowed_field_keys, path)
            if "visible" not in field:
                errors.append(f"{path}.visible is required")
            else:
                _validate_bool(errors, field["visible"], f"{path}.visible")
            if "label" not in field:
                errors.append(f"{path}.label is required")
            else:
                _validate_text(
                    errors,
                    field["label"],
                    f"{path}.label",
                    LABEL_MAX_LEN,
                    allow_null=True,
                )

    item_columns = config.get("item_columns")
    if not isinstance(item_columns, list):
        errors.append("item_columns must be a list")
    else:
        seen_columns = set()
        allowed_column_keys = {"id", "visible", "label"}
        for index, column in enumerate(item_columns):
            path = f"item_columns[{index}]"
            if not isinstance(column, dict):
                errors.append(f"{path} must be an object")
                continue
            _unknown_keys(errors, column, allowed_column_keys, path)
            if "id" not in column:
                errors.append(f"{path}.id is required")
            else:
                column_id = column["id"]
                # Item columns are intentionally free-form: the built-in
                # ids bind to rendered document data, but a preset may also
                # add custom columns that render only a header and blank
                # cells.  The id must still be a non-empty, unique, safe string.
                if not isinstance(column_id, str) or not column_id.strip():
                    errors.append(f"{path}.id must be a non-empty string")
                elif _contains_forbidden_markup(column_id):
                    errors.append(f"{path}.id contains forbidden markup")
                elif not printed((column_id,), document_type):
                    errors.append(f"{path}.id is not printed on this document: {column_id}")
                elif column_id in seen_columns:
                    errors.append(f"{path}.id is duplicated: {column_id}")
                else:
                    seen_columns.add(column_id)
            if "visible" not in column:
                errors.append(f"{path}.visible is required")
            else:
                _validate_bool(errors, column["visible"], f"{path}.visible")
            if "label" not in column:
                errors.append(f"{path}.label is required")
            else:
                _validate_text(errors, column["label"], f"{path}.label", LABEL_MAX_LEN)

    custom_blocks = config.get("custom_blocks")
    if not isinstance(custom_blocks, list):
        errors.append("custom_blocks must be a list")
    else:
        if len(custom_blocks) > CUSTOM_BLOCK_MAX_COUNT:
            errors.append(
                f"custom_blocks cannot contain more than {CUSTOM_BLOCK_MAX_COUNT} blocks"
            )
        allowed_block_keys = {"id", "placement", "title", "content", "order"}
        for index, block in enumerate(custom_blocks):
            path = f"custom_blocks[{index}]"
            if not isinstance(block, dict):
                errors.append(f"{path} must be an object")
                continue
            _unknown_keys(errors, block, allowed_block_keys, path)
            for required_key in ("id", "placement", "title", "content"):
                if required_key not in block:
                    errors.append(f"{path}.{required_key} is required")

            if "id" in block:
                # The schema only constrains custom-block ids to be strings;
                # unlike labels/titles, ids have no user-facing length limit.
                block_id = block["id"]
                if not isinstance(block_id, str):
                    errors.append(f"{path}.id must be a string")
                elif _contains_forbidden_markup(block_id):
                    errors.append(f"{path}.id contains forbidden markup")
            if "placement" in block:
                placement = block["placement"]
                if placement not in placements:
                    errors.append(f"{path}.placement is invalid: {placement}")
            if "title" in block:
                _validate_text(
                    errors,
                    block["title"],
                    f"{path}.title",
                    CUSTOM_BLOCK_TITLE_MAX_LEN,
                )
            if "content" in block:
                _validate_text(
                    errors,
                    block["content"],
                    f"{path}.content",
                    CUSTOM_BLOCK_CONTENT_MAX_LEN,
                )
            if "order" in block:
                if type(block["order"]) is not int:
                    errors.append(f"{path}.order must be an integer")

    _validate_document_options(errors, config, keys)

    return errors


def normalize_config(config: dict) -> dict:
    """Return a copy with schema defaults materialized.

    ``custom_blocks[].order`` is optional on the wire and has a default of
    zero.  Persisting that default keeps API payloads deterministic while
    leaving the public validator side-effect free.
    """

    normalized = deepcopy(config)
    for block in normalized.get("custom_blocks", []):
        if isinstance(block, dict):
            block.setdefault("order", 0)
    return normalized


def validate_or_raise(config: dict, document_type: str) -> dict:
    """Validate and return ``config`` or raise :class:`ConfigValidationError`."""

    errors = validate_config(config, document_type)
    if errors:
        raise ConfigValidationError(errors)
    return config
