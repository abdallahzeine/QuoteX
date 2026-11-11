"""Bounded safe YAML; metadata stays inert and retains YAML scalar/container types."""
import yaml
from yaml.events import AliasEvent, CollectionStartEvent, CollectionEndEvent, ScalarEvent
from .parser import SkillFormatError

MAX_YAML_CHARS = 200 * 1024
MERGE_TAG = 'tag:yaml.org,2002:merge'


class MetadataDumper(yaml.SafeDumper):
    """Retain SafeLoader's !!omap/!!pairs list-of-pairs representation."""


def _represent_list(dumper, value):
    if value and all(isinstance(pair, tuple) and len(pair) == 2 for pair in value):
        nodes = [dumper.represent_mapping('tag:yaml.org,2002:map', [pair]) for pair in value]
        return yaml.nodes.SequenceNode('tag:yaml.org,2002:pairs', nodes)
    return dumper.represent_sequence('tag:yaml.org,2002:seq', value)


MetadataDumper.add_representer(list, _represent_list)


def _bounded(value, ancestors=(), depth=0, budget=None):
    budget = [10000] if budget is None else budget
    budget[0] -= 1
    if depth > 32 or budget[0] < 0 or id(value) in ancestors:
        raise SkillFormatError("Metadata is too deep, recursive or complex")
    if isinstance(value, (dict, list, tuple, set)):
        children = list(value.items()) if isinstance(value, dict) else value
        for child in children:
            _bounded(child, (*ancestors, id(value)), depth + 1, budget)


def load_mapping(text):
    if len(text) > MAX_YAML_CHARS:
        raise SkillFormatError("Front matter exceeds metadata limit")
    try:
        depth = aliases = count = 0
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            if isinstance(event, ScalarEvent) and (
                    event.tag == MERGE_TAG or (event.value == '<<' and event.implicit[0])):
                # Merge expansion runs inside safe_load and can double work per level.
                raise SkillFormatError("Merge keys (<<) are not supported in front matter")
            count += 1
            aliases += isinstance(event, AliasEvent)
            depth += isinstance(event, CollectionStartEvent)
            depth -= isinstance(event, CollectionEndEvent)
            if depth > 32 or aliases > 50 or count > 10000:
                raise SkillFormatError("Front matter is too deep or complex")
        value = yaml.safe_load(text)
        if not isinstance(value, dict):
            raise SkillFormatError("Front matter must be a mapping")
        _bounded(value)
        return value
    except (yaml.YAMLError, RecursionError, ValueError, TypeError) as error:
        raise SkillFormatError(f"Invalid safe YAML: {error}") from error


def dump_mapping(value):
    _bounded(value)
    try:
        text = yaml.dump(value, Dumper=MetadataDumper, allow_unicode=True, sort_keys=False)
    except (yaml.YAMLError, RecursionError, ValueError, TypeError) as error:
        raise SkillFormatError("Metadata cannot be represented as safe YAML") from error
    try:
        text.encode('utf-8')
    except UnicodeError as error:
        raise SkillFormatError('Metadata is not valid UTF-8 text') from error
    if len(text) > MAX_YAML_CHARS:
        raise SkillFormatError("Metadata exceeds size limit")
    load_mapping(text)  # exported metadata must satisfy the same bounded parser
    return text
