"""SKILL.md front matter and body (SPEC 10.1, 10.3). Contract stub.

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


def parse_skill_md(text: str) -> ParsedSkill:
    """Split the front matter from the body (a leading BOM and CRLF line ends are
    accepted), strip the body, and validate with ``validate_skill``. Raises
    SkillFormatError when the front matter is missing or not a mapping."""
    raise NotImplementedError


def validate_skill(skill: ParsedSkill) -> None:
    """``name`` matches NAME_PATTERN; ``description`` is 1 to 1,024 characters after
    stripping; ``body`` is at most 50,000 characters. Raises SkillFormatError."""
    raise NotImplementedError


def render_skill_md(skill: ParsedSkill) -> str:
    """The SKILL.md text for export: front matter (name, description, metadata) and body.
    ``parse_skill_md(render_skill_md(s)) == s``."""
    raise NotImplementedError
