"""Built-in and stored skills, and the index for the prompt (SPEC 10.2, 10.4).

Built-in skills are folders under ``BUILTIN_DIR`` (each with SKILL.md and optional text
files), read-only, disabled through ``AgentSettings.disabled_builtin_skills``. Stored
skills are ``Skill`` rows with their ``SkillFile`` rows. A stored skill with the same name
as a built-in one replaces it.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from importlib.resources import files

from agent.models import AgentSettings

logger = logging.getLogger("agent")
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


def _log_broken_builtin(folder, error):
    logger.error('Built-in skill %r is unusable and was skipped: %s: %s',
                 folder.name, type(error).__name__, error)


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
        except (OSError, UnicodeError, ValueError, SkillFormatError, SkillImportError) as error:
            _log_broken_builtin(folder, error)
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
    """``name: description`` of each enabled skill for the system prompt, by name, within
    ``max_index_skills`` and ``max_index_chars``; a last line counts the skills left out.
    One query of three columns: no reference files, no body."""
    from agent.conf import agent_conf
    from agent.models import Skill
    settings = settings if settings is not None else AgentSettings.load()
    limits = agent_conf.SKILLS
    stored = list(Skill.objects.values_list('name', 'description', 'enabled'))
    masked = {name for name, _, _ in stored}  # a stored row, enabled or not, masks a built-in
    entries = {b.name: b.description for b in builtin_skills()
               if b.name not in masked and b.name not in settings.disabled_builtin_skills}
    entries.update({name: description for name, description, enabled in stored if enabled})
    lines, used = [], 0
    for name in sorted(entries):
        line = f"{name}: {' '.join(entries[name].splitlines())}"
        if len(lines) >= limits['max_index_skills'] or used + len(line) + 1 > limits['max_index_chars']:
            break
        lines.append(line)
        used += len(line) + 1
    if len(lines) < len(entries):
        lines.append(f"[{len(entries) - len(lines)} more skills are not listed to keep this "
                     "index short. If the user names one, you can still call skill_load with it.]")
    return "\n".join(lines)


def _info(name, settings=None, *, include_disabled=False):
    infos = list_skills(settings=settings)
    for info in infos:
        if info.name == name and (info.enabled or include_disabled):
            return info
    available = ', '.join(s.name for s in infos if s.enabled) or '(none)'
    raise SkillNotFound(f"Unknown or disabled skill {name!r}. Available skills: {available}")


def stored_metadata(row):
    """The extra front matter of a stored row; a corrupt column is a SkillFormatError."""
    from .parser import SkillFormatError
    from ._yaml import load_mapping
    if not row.metadata_yaml:
        return {}
    try:
        return load_mapping(row.metadata_yaml)
    except SkillFormatError as error:
        raise SkillFormatError(
            f'The stored metadata of skill "{row.name}" is corrupt ({error}). '
            'Fix or delete the skill.') from error


def management_bundle(name):
    """Effective content for export and management, including disabled overrides and metadata."""
    from agent.models import Skill
    from .importer import SkillBundle
    from .parser import ParsedSkill
    info = _info(name, include_disabled=True)
    if info.source == SOURCE_STORED:
        row = Skill.objects.get(pk=info.skill_id)
        return SkillBundle(ParsedSkill(row.name, row.description, row.body, stored_metadata(row)),
                           dict(row.files.values_list('path', 'content')))
    return _builtin_bundle(BUILTIN_DIR / info.name)


@dataclass(frozen=True)
class LoadedSkill:
    name: str
    body: str
    files: tuple[str, ...]  # relative paths, SKILL.md excluded


def _not_found(name, settings, reason='Unknown or disabled skill'):
    available = ', '.join(s.name for s in list_skills(settings=settings) if s.enabled) or '(none)'
    return SkillNotFound(f"{reason} {name!r}. Available skills: {available}")


def _stored_row(name):
    from agent.models import Skill
    return Skill.objects.filter(name=name).first()


def _builtin_folder(name, settings):
    """The folder of an enabled built-in skill with no stored override, else None."""
    from .parser import NAME_PATTERN
    if not NAME_PATTERN.fullmatch(name) or name in settings.disabled_builtin_skills:
        return None
    folder = BUILTIN_DIR / name
    return folder if folder.is_dir() else None


def load_skill(name: str, *, settings: AgentSettings | None = None) -> LoadedSkill:
    """Body and file names of one enabled skill; no metadata and no scan of the others."""
    from .parser import SkillFormatError
    from .importer import SkillImportError
    settings = settings if settings is not None else AgentSettings.load()
    row = _stored_row(name)  # a stored row, enabled or not, masks the built-in
    if row is not None:
        if not row.enabled:
            raise _not_found(name, settings)
        return LoadedSkill(row.name, row.body, tuple(sorted(row.files.values_list('path', flat=True))))
    folder = _builtin_folder(name, settings)
    if folder is not None:
        try:
            bundle = _builtin_bundle(folder)
        except (OSError, UnicodeError, ValueError, SkillFormatError, SkillImportError) as error:
            _log_broken_builtin(folder, error)
        else:
            return LoadedSkill(bundle.skill.name, bundle.skill.body, tuple(sorted(bundle.files)))
    raise _not_found(name, settings)


def load_body(name: str, *, settings: AgentSettings | None = None) -> str:
    return load_skill(name, settings=settings).body


def _builtin_file_paths(folder):
    from ._paths import reference_path
    return sorted(reference_path(p.relative_to(folder).as_posix())
                  for p in folder.rglob('*') if p.is_file() and p.name != 'SKILL.md')


def read_file(name: str, path: str, *, settings: AgentSettings | None = None) -> str:
    """Text of one reference file; a stored row is read by path, a built-in file by path."""
    from ._paths import reference_path, contained
    from agent.models import SkillFile
    settings = settings if settings is not None else AgentSettings.load()
    row = _stored_row(name)
    folder = None
    if row is not None and not row.enabled:
        raise _not_found(name, settings)
    if row is None:
        folder = _builtin_folder(name, settings)
        if folder is None:
            raise _not_found(name, settings)

    def available():
        paths = (sorted(row.files.values_list('path', flat=True)) if row is not None
                 else _builtin_file_paths(folder))
        return ', '.join(paths) or '(none)'
    if isinstance(path, str) and path.rsplit('/', 1)[-1].lower() == 'skill.md':
        raise SkillNotFound(f"{path!r} is the skill's instructions, not a reference file: call "
                            f"skill_load with the skill name. Available files: {available()}")
    try:
        reference_path(path)
    except ValueError as error:
        raise SkillNotFound(f"Invalid reference path. Available files: {available()}") from error
    try:
        if row is not None:
            found = SkillFile.objects.filter(skill=row, path=path).first()
            if found is not None:
                return found.content
        elif path in _builtin_file_paths(folder):
            return _read_text(contained(folder, path))
    except (ValueError, OSError, UnicodeError) as error:
        raise SkillNotFound(f"Invalid reference path. Available files: {available()}") from error
    raise SkillNotFound(f"Missing reference {path!r}. Available files: {available()}")
