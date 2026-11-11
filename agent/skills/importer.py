"""Skill import and export (SPEC 10.3).

Import accepts one ``SKILL.md`` or a ``.zip`` of one skill folder (``<folder>/SKILL.md``
plus text files, or the same files at the zip root). Limits (``agent_conf.SKILLS``): up to
50 files besides SKILL.md, text only (UTF-8), 200 KB each, 2 MB in total; no absolute
paths, no ``..`` segments, no backslash or drive letters. Script files are stored as text
and never executed. Export returns the same zip layout: ``<name>/SKILL.md`` and the files.
"""

from dataclasses import dataclass, field
from typing import Mapping

from agent.models import Skill
from agent.skills.parser import ParsedSkill


class SkillImportError(ValueError):
    """The upload breaks a rule; the message names the file and the rule."""


@dataclass(frozen=True)
class SkillBundle:
    skill: ParsedSkill
    files: Mapping[str, str] = field(default_factory=dict)  # relative path -> text
    # Byte size of the SKILL.md the user uploaded. Import measures that, so the limits are
    # exact on what was sent; None (editor, built-in) measures the canonical rendering.
    skill_md_bytes: int | None = None


def upload_limit() -> int:
    """Transport cap for a raw upload: the content limit plus room for ZIP headers and
    names (a separate boundary from the content limits that read_entries enforces)."""
    from agent.conf import agent_conf
    limits = agent_conf.SKILLS
    return limits['max_total_bytes'] + (limits['max_files'] + 1) * 1024 + 4096


def read_upload(filename: str, data: bytes) -> SkillBundle:
    from .parser import parse_skill_md, SkillFormatError
    from agent.conf import agent_conf
    from ._zip import read_entries
    try:
        if filename.lower() == 'skill.md':
            if len(data) > agent_conf.SKILLS['max_file_bytes']:
                raise SkillImportError("SKILL.md exceeds file byte limit")
            bundle = SkillBundle(parse_skill_md(data.decode('utf-8')), skill_md_bytes=len(data))
        elif filename.lower().endswith('.zip'):
            if len(data) > upload_limit():
                raise SkillImportError("Upload is too large")
            entries = read_entries(data)
            text = entries.pop('SKILL.md')
            bundle = SkillBundle(parse_skill_md(text), entries,
                                 skill_md_bytes=len(text.encode('utf-8')))
        else:
            raise SkillImportError("Upload must be SKILL.md or a ZIP")
        validate_bundle(bundle)
        return bundle
    except (SkillFormatError, UnicodeError) as error:
        raise SkillImportError(str(error)) from error


def validate_bundle(bundle: SkillBundle, *, check_sizes: bool = True) -> None:
    """Raise SkillImportError unless the bundle is storable. ``check_sizes=False`` skips the
    byte limits (an export of stored content must not depend on how it re-renders)."""
    from agent.conf import agent_conf
    from .parser import render_skill_md, SkillFormatError
    from ._paths import reference_path, path_key
    limits = agent_conf.SKILLS
    try:
        rendered = render_skill_md(bundle.skill)
        if len(bundle.files) > limits['max_files']:
            raise ValueError("Too many reference files")
        seen = {}
        for path in bundle.files:
            key = path_key(path) if isinstance(path, str) else path
            if seen.setdefault(key, path) != path:
                raise ValueError(f"Duplicate reference path: {seen[key]!r} and {path!r} differ "
                                 "only by case or Unicode form")
        total = 0
        skill_md = bundle.skill_md_bytes
        if skill_md is None:
            skill_md = len(rendered.encode('utf-8'))
        for path, content in [('SKILL.md', rendered), *bundle.files.items()]:
            if path != 'SKILL.md' or path in bundle.files:
                reference_path(path)
            if not isinstance(content, str) or '\x00' in content:
                raise ValueError(f"{path}: expected UTF-8 text without NUL")
            size = skill_md if path == 'SKILL.md' else len(content.encode('utf-8'))
            if check_sizes and size > limits['max_file_bytes']:
                raise ValueError(f"{path}: file byte limit exceeded")
            total += size
        if check_sizes and total > limits['max_total_bytes']:
            raise ValueError("Total uncompressed byte limit exceeded")
    except (ValueError, UnicodeError, SkillFormatError) as error:
        raise SkillImportError(str(error)) from error


def save_bundle(bundle: SkillBundle, *, user, replace: bool = False) -> Skill:
    from django.db import transaction, IntegrityError
    from agent.models import SkillFile
    from ._yaml import dump_mapping
    validate_bundle(bundle)
    try:
        with transaction.atomic():
            row = Skill.objects.select_for_update().filter(name=bundle.skill.name).first()
            if row and not replace:
                raise SkillImportError("A stored skill with this name already exists")
            if row is None:
                row = Skill(name=bundle.skill.name, created_by=user, enabled=True)
            row.description, row.body = bundle.skill.description, bundle.skill.body
            row.metadata_yaml = dump_mapping(dict(bundle.skill.metadata))
            row.save()
            row.files.all().delete()
            SkillFile.objects.bulk_create([SkillFile(skill=row, path=p, content=c)
                                           for p, c in bundle.files.items()])
            return row
    except IntegrityError as error:
        raise SkillImportError("A stored skill with this name already exists") from error


def export_zip(name: str) -> bytes:
    from io import BytesIO
    from zipfile import ZipFile, ZIP_DEFLATED
    from .registry import management_bundle
    from .parser import render_skill_md
    bundle = management_bundle(name)
    validate_bundle(bundle, check_sizes=False)
    output = BytesIO()
    with ZipFile(output, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr(f'{name}/SKILL.md', render_skill_md(bundle.skill).encode('utf-8'))
        for path, content in sorted(bundle.files.items()):
            archive.writestr(f'{name}/{path}', content.encode('utf-8'))
    return output.getvalue()
