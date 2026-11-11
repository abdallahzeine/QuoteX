"""SKILL.md front matter and body (SPEC 10.1, 10.3).

Format::

    ---
    name: quote-to-cash
    description: How to take a request from quote to paid invoice.
    ---
    Markdown body...

The front matter is YAML (``yaml.safe_load``); keys other than name and description are
kept in ``metadata``.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

NAME_PATTERN = re.compile(r"^[a-z0-9-]{1,64}$")
MAX_DESCRIPTION_CHARS = 1_024
MAX_BODY_CHARS = 50_000


class SkillFormatError(ValueError):
    """The text is not a valid SKILL.md; the message names the problem."""


@dataclass(frozen=True)
class ParsedSkill:
    name: str
    description: str
    body: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


def normalize_body(text: str) -> str:
    """The one body form: LF line ends, no leading or trailing whitespace. Import and the
    editor both store this, so export then import returns the same body."""
    return text.replace("\r\n", "\n").strip()


def parse_skill_md(text: str) -> ParsedSkill:
    """Parse bounded, safe front matter and a stripped Markdown body."""
    from ._yaml import load_mapping
    if not isinstance(text, str) or len(text) > 2 * 1024 * 1024:
        raise SkillFormatError("SKILL.md is too large or not text")
    text = text.removeprefix("\ufeff").replace("\r\n", "\n")
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        raise SkillFormatError("SKILL.md must start with --- front matter")
    try:
        end = lines.index("---", 1)
    except ValueError as error:
        raise SkillFormatError("Missing closing --- front matter boundary") from error
    data = load_mapping("\n".join(lines[1:end]))
    name, description = data.pop("name", None), data.pop("description", None)
    skill = ParsedSkill(name, description.strip() if isinstance(description, str) else description,
                        normalize_body("\n".join(lines[end + 1:])), data)
    validate_skill(skill)
    return skill


def validate_skill(skill: ParsedSkill) -> None:
    from agent.conf import agent_conf
    from ._yaml import dump_mapping
    limits = agent_conf.SKILLS
    if not isinstance(skill.name, str) or not NAME_PATTERN.fullmatch(skill.name):
        raise SkillFormatError("Name must contain 1-64 lowercase letters, digits or hyphens")
    if not isinstance(skill.description, str) or not 1 <= len(skill.description.strip()) <= limits['max_description_chars']:
        raise SkillFormatError("Description is empty or exceeds its character limit")
    if not isinstance(skill.body, str) or len(skill.body) > limits['max_body_chars']:
        raise SkillFormatError("Body exceeds its character limit or is not text")
    if "\x00" in skill.body or "\x00" in skill.description:
        raise SkillFormatError("SKILL.md must be text without NUL")
    if not isinstance(skill.metadata, Mapping) or any(k in skill.metadata for k in ('name', 'description')):
        raise SkillFormatError("Metadata must be a mapping of extra front matter")
    dump_mapping(dict(skill.metadata))


def render_skill_md(skill: ParsedSkill) -> str:
    from ._yaml import dump_mapping
    validate_skill(skill)
    data = {'name': skill.name, 'description': skill.description}
    data.update(skill.metadata)
    header = dump_mapping(data)
    return f"---\n{header}---\n{skill.body}\n"
