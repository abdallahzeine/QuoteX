"""Built-in and stored skills, and the index for the prompt (SPEC 10.2, 10.4). Contract
stub.

Built-in skills are folders under ``BUILTIN_DIR`` (each with SKILL.md and optional text
files), read-only, disabled through ``AgentSettings.disabled_builtin_skills``. Stored
skills are ``Skill`` rows with their ``SkillFile`` rows. A stored skill with the same name
as a built-in one replaces it.
"""

from dataclasses import dataclass
from pathlib import Path

from agent.models import AgentSettings

BUILTIN_DIR = Path(__file__).resolve().parent / "builtin"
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


def builtin_skills() -> list[SkillInfo]:
    """Every folder under BUILTIN_DIR with a valid SKILL.md, sorted by name; ``enabled``
    is True here (settings are applied by ``list_skills``)."""
    raise NotImplementedError


def list_skills(*, settings: AgentSettings | None = None) -> list[SkillInfo]:
    """Stored skills and the built-in ones they do not replace, sorted by name, with
    ``enabled`` from the row or from ``disabled_builtin_skills``."""
    raise NotImplementedError


def skill_index(*, settings: AgentSettings | None = None) -> str:
    """One line per enabled skill, ``name: description``; empty when there is none."""
    raise NotImplementedError


def load_body(name: str, *, settings: AgentSettings | None = None) -> str:
    """The body of the enabled skill ``name``. Raises SkillNotFound."""
    raise NotImplementedError


def read_file(name: str, path: str, *, settings: AgentSettings | None = None) -> str:
    """One file of the enabled skill ``name``. ``path`` must be relative with no ``..``
    segment (built-in files are read only from inside the skill folder). Raises
    SkillNotFound."""
    raise NotImplementedError
