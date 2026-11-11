"""Skill import and export (SPEC 10.3). Contract stub.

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


def read_upload(filename: str, data: bytes) -> SkillBundle:
    """Parse an uploaded ``SKILL.md`` (by name, case-insensitive) or ``.zip`` into a
    validated bundle. Raises SkillImportError (wrapping SkillFormatError)."""
    raise NotImplementedError


def validate_bundle(bundle: SkillBundle) -> None:
    """Apply the file count, size, text and path rules above. Raises SkillImportError."""
    raise NotImplementedError


def save_bundle(bundle: SkillBundle, *, user, replace: bool = False) -> Skill:
    """Store the bundle as a Skill with SkillFile rows in one transaction. An existing
    stored skill of the same name is replaced only with ``replace``; otherwise
    SkillImportError."""
    raise NotImplementedError


def export_zip(name: str) -> bytes:
    """The zip of an enabled or disabled skill, stored or built-in. Raises
    ``registry.SkillNotFound``."""
    raise NotImplementedError
