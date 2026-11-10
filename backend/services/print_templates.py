from copy import deepcopy
from dataclasses import dataclass

from django.db import transaction

from backend.models import PrintPreset
from backend.print_presets.defaults import get_factory_default
from backend.print_presets.schema import CONFIG_VERSION, DOCUMENT_TYPES
from backend.print_presets.validation import ConfigValidationError, normalize_config, validate_or_raise
from .errors import RuleViolation, ValidationFailed

__all__ = (
    "get_print_template",
    "get_factory_print_template",
    "save_print_template",
    "reset_print_template",
)


@dataclass(frozen=True)
class PrintTemplate:
    document_type: str
    config: dict
    config_version: int
    preset: PrintPreset | None = None


def _check_document_type(document_type):
    if not isinstance(document_type, str) or document_type not in DOCUMENT_TYPES:
        raise RuleViolation("document_type must be one of: " + ", ".join(DOCUMENT_TYPES) + ".")


def _saved_template(preset):
    return PrintTemplate(
        preset.document_type, deepcopy(preset.config), preset.config_version, preset
    )


def get_print_template(user, document_type):
    _check_document_type(document_type)
    preset = PrintPreset.objects.filter(owner=user, document_type=document_type).first()
    if preset is None:
        return PrintTemplate(document_type, get_factory_default(document_type), CONFIG_VERSION)
    return _saved_template(preset)


def get_factory_print_template(document_type):
    _check_document_type(document_type)
    return get_factory_default(document_type)


def save_print_template(user, document_type, config):
    _check_document_type(document_type)
    if config is None:
        raise RuleViolation("config is required.")
    config = deepcopy(config)
    try:
        validate_or_raise(config, document_type)
    except ConfigValidationError as error:
        raise ValidationFailed(
            error.errors, message="Invalid print template configuration."
        ) from error
    config = normalize_config(config)
    with transaction.atomic():
        preset, _ = PrintPreset.objects.update_or_create(
            owner=user,
            document_type=document_type,
            defaults={"config": config, "config_version": config["version"]},
        )
    return _saved_template(preset)


def reset_print_template(user, document_type):
    _check_document_type(document_type)
    PrintPreset.objects.filter(owner=user, document_type=document_type).delete()
