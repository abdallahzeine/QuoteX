"""Built-in and stored skills, and the index for the prompt (SPEC 10.2, 10.4).

Built-in skills are folders under ``BUILTIN_DIR`` (each with SKILL.md and optional text
files), read-only, disabled through ``AgentSettings.disabled_builtin_skills``. Stored
skills are ``Skill`` rows with their ``SkillFile`` rows. A stored skill with the same name
as a built-in one replaces it.
"""

from dataclasses import dataclass
from pathlib import Path
from importlib.resources import files

from agent.models import AgentSettings

BUILTIN_DIR = Path(str(files("agent.skills").joinpath("builtin")))
SOURCE_BUILTIN = "builtin"
SOURCE_STORED = "stored"


class SkillNotFound(LookupError):
    """No enabled skill (or file) by that name; the message lists what exists."""


@dataclass(frozen=True)
class SkillInfo:
    name: str
    description: str
    source: str  # SOURCE_BUILTIN or SOURCE_STORED
    enabled: bool
    files: tuple[str, ...] = ()  # relative paths, SKILL.md excluded
    skill_id: int | None = None  # the Skill row id for stored skills
    overrides_builtin: bool = False


def _read_text(path):
    from agent.conf import agent_conf
    limit = agent_conf.SKILLS['max_file_bytes']
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Builtin file exceeds byte limit')
    return data.decode('utf-8')


def _builtin_bundle(folder):
    from .parser import parse_skill_md
    from ._paths import contained, reference_path
    from .importer import SkillBundle, validate_bundle
    if folder.is_symlink() or not folder.resolve().is_relative_to(BUILTIN_DIR.resolve()):
        raise ValueError("Builtin folder escapes package")
    skill = parse_skill_md(_read_text(contained(folder, 'SKILL.md')))
    if skill.name != folder.name:
        raise ValueError("Builtin name differs from folder")
    files = {}
    for path in folder.rglob('*'):
        if path.is_file() and path.name != 'SKILL.md':
            relative = reference_path(path.relative_to(folder).as_posix())
            files[relative] = _read_text(contained(folder, relative))
            from agent.conf import agent_conf
            if len(files) > agent_conf.SKILLS['max_files']:
                raise ValueError('Too many builtin reference files')
    bundle = SkillBundle(skill, files)
    validate_bundle(bundle)
    return bundle


def builtin_skills() -> list[SkillInfo]:
    from .parser import SkillFormatError
    from .importer import SkillImportError
    result = []
    if not BUILTIN_DIR.is_dir():
        return result
    for folder in sorted(BUILTIN_DIR.iterdir()):
        if not folder.is_dir():
            continue
        try:
            bundle = _builtin_bundle(folder)
        except (OSError, UnicodeError, ValueError, SkillFormatError, SkillImportError):
            continue
        result.append(SkillInfo(bundle.skill.name, bundle.skill.description, SOURCE_BUILTIN,
                                True, tuple(sorted(bundle.files))))
    return result


def list_skills(*, settings: AgentSettings | None = None) -> list[SkillInfo]:
    from dataclasses import replace
    from agent.models import Skill
    settings = settings if settings is not None else AgentSettings.load()
    builtins = {s.name: s for s in builtin_skills()}
    effective = {name: replace(info, enabled=name not in settings.disabled_builtin_skills)
                 for name, info in builtins.items()}
    for row in Skill.objects.prefetch_related('files').all():
        effective[row.name] = SkillInfo(row.name, row.description, SOURCE_STORED, row.enabled,
            tuple(sorted(f.path for f in row.files.all())), row.pk, row.name in builtins)
    return sorted(effective.values(), key=lambda info: info.name)


def skill_index(*, settings: AgentSettings | None = None) -> str:
    return "\n".join(f"{s.name}: {' '.join(s.description.splitlines())}"
                     for s in list_skills(settings=settings) if s.enabled)


def _info(name, settings=None, *, include_disabled=False):
    infos = list_skills(settings=settings)
    for info in infos:
        if info.name == name and (info.enabled or include_disabled):
            return info
    available = ', '.join(s.name for s in infos if s.enabled) or '(none)'
    raise SkillNotFound(f"Unknown or disabled skill {name!r}. Available skills: {available}")


def management_bundle(name):
    """Resolve effective management content, including disabled overrides."""
    from agent.models import Skill
    from .importer import SkillBundle
    from .parser import ParsedSkill
    from ._yaml import load_mapping
    info = _info(name, include_disabled=True)
    if info.source == SOURCE_STORED:
        row = Skill.objects.get(pk=info.skill_id)
        metadata = load_mapping(row.metadata_yaml) if row.metadata_yaml else {}
        return SkillBundle(ParsedSkill(row.name, row.description, row.body, metadata),
                           dict(row.files.values_list('path', 'content')))
    return _builtin_bundle(BUILTIN_DIR / info.name)


def load_body(name: str, *, settings: AgentSettings | None = None) -> str:
    _info(name, settings)
    return management_bundle(name).skill.body


def read_file(name: str, path: str, *, settings: AgentSettings | None = None) -> str:
    from ._paths import reference_path
    info = _info(name, settings)
    try:
        reference_path(path)
        if path in info.files:
            return management_bundle(name).files[path]
    except (ValueError, OSError, UnicodeError) as error:
        raise SkillNotFound(f"Invalid reference path. Available files: {', '.join(info.files)}") from error
    raise SkillNotFound(f"Missing reference {path!r}. Available files: {', '.join(info.files)}")
