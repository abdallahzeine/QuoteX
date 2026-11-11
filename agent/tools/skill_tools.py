"""skill_load and skill_read_file (SPEC 10.4). Contract stub.

Both read enabled skills through ``skills.registry`` (a stored skill replaces a built-in
one of the same name). An unknown or disabled skill, or a missing file, is an error
result listing what exists.
"""

from agent.tools.base import Risk, Tool, ToolContext, ToolResult

_NAME = {"type": "string", "pattern": "^[a-z0-9-]{1,64}$",
         "description": "The skill name, as listed in the system prompt."}


def _load(ctx: ToolContext, args: dict) -> ToolResult:
    """Content ``{"name", "body", "files": [paths]}``; summary ``'Loaded skill "<name>"'``."""
    raise NotImplementedError


def _read_file(ctx: ToolContext, args: dict) -> ToolResult:
    """Content ``{"name", "path", "content"}``. ``path`` is relative to the skill folder."""
    raise NotImplementedError


TOOLS = (
    Tool("skill_load", "Load an installed skill's instructions. Call it before starting a "
         "task that a listed skill's description covers, then follow the instructions.",
         {"type": "object", "properties": {"name": _NAME}, "required": ["name"],
          "additionalProperties": False},
         Risk.READ, "skill", _load),
    Tool("skill_read_file", "Read one reference file of a skill, when its instructions "
         "point to it.",
         {"type": "object",
          "properties": {"name": _NAME,
                         "path": {"type": "string", "minLength": 1, "maxLength": 255,
                                  "description": "Relative path inside the skill folder."}},
          "required": ["name", "path"], "additionalProperties": False},
         Risk.READ, "skill", _read_file),
)
