"""skill_load and skill_read_file (SPEC 10.4).

Both read enabled skills through the public ``skills.registry`` API (a stored skill replaces
a built-in one of the same name). An unknown or disabled skill, or a missing file, is an
error result listing what exists.

A legal skill is larger than one tool result (a 50,000-character body, 200 KB files), so
both tools return plain text in parts that fit ``max_tool_result_chars``. The reference
file list comes first, so a long body never hides it, and every part that is not the last
ends with a note giving the characters left and the ``offset`` of the next call.
"""

from agent.tools.base import Risk, Tool, ToolContext, ToolResult

_NAME = {"type": "string", "pattern": "^[a-z0-9-]{1,64}$",
         "description": "The skill name, as listed in the system prompt."}
_PAGING = {
    "offset": {"type": "integer", "minimum": 0,
               "description": "Character to start at. Use the offset a previous part's "
                              "closing note gives; default 0."},
    "limit": {"type": "integer", "minimum": 1,
              "description": "Most characters to return. Optional; a part is never larger "
                             "than the result budget."},
}
_NOTE_RESERVE = 300  # characters kept for the range header and the closing note
_MIN_PART = 200


def _budget() -> int:
    from agent.runtime.limits import effective_limits
    return effective_limits().max_tool_result_chars


def _part(text: str, args: dict, header: str):
    """``(start, end)`` of the slice to return, or None when ``offset`` is past the end."""
    start = args.get('offset', 0)
    if start > len(text) or (start == len(text) and text):
        return None
    room = max(_budget() - len(header) - _NOTE_RESERVE, _MIN_PART)
    return start, min(start + min(args.get('limit') or room, room), len(text))


def _past_end(args: dict, total: int) -> ToolResult:
    return ToolResult.error(f"offset {args.get('offset', 0)} is past the end: the text has "
                            f"{total} characters. Use an offset below {total}.")


def _range(start: int, end: int, total: int) -> str:
    return '' if (start, end) == (0, total) else f', characters {start} to {end - 1} of {total}'


def _note(tool: str, end: int, total: int, same: str) -> str:
    if end >= total:
        return ''
    return (f"\n\n[{total - end} characters remain. To read the next part, call {tool} "
            f"again with {same} and offset={end}.]")


def _load(ctx: ToolContext, args: dict) -> ToolResult:
    """Plain text: the file list first, then the instructions (a part of them when long)."""
    from agent.skills import registry
    try:
        skill = registry.load_skill(args['name'])
    except registry.SkillNotFound as error:
        return ToolResult.error(str(error))
    files = ', '.join(skill.files) if skill.files else 'none'
    head = f'Skill "{skill.name}". Reference files (read with skill_read_file): {files}.\n' \
        if not args.get('offset') else f'Skill "{skill.name}".\n'
    window = _part(skill.body, args, head)
    if window is None:
        return _past_end(args, len(skill.body))
    start, end = window
    text = (f"{head}Instructions{_range(start, end, len(skill.body))}:\n{skill.body[start:end]}"
            f"{_note('skill_load', end, len(skill.body), 'the same name')}")
    partial = (start, end) != (0, len(skill.body))
    summary = f'Loaded skill "{skill.name}"' + (f' (characters {start} to {end - 1})' if partial else '')
    return ToolResult(text, summary=summary)


def _read_file(ctx: ToolContext, args: dict) -> ToolResult:
    """Plain text: one header line, then the file (a part of it when long)."""
    from agent.skills import registry
    try:
        content = registry.read_file(args['name'], args['path'])
    except registry.SkillNotFound as error:
        return ToolResult.error(str(error))
    head = f'File "{args["path"]}" of skill "{args["name"]}"'
    window = _part(content, args, head)
    if window is None:
        return _past_end(args, len(content))
    start, end = window
    text = (f"{head}{_range(start, end, len(content))}:\n{content[start:end]}"
            f"{_note('skill_read_file', end, len(content), 'the same name, the same path')}")
    partial = (start, end) != (0, len(content))
    summary = (f'Read skill "{args["name"]}" file "{args["path"]}"'
               + (f' (characters {start} to {end - 1})' if partial else ''))
    return ToolResult(text, summary=summary)


TOOLS = (
    Tool("skill_load", "Load an installed skill's instructions. Call it before starting a "
         "task that a listed skill's description covers, then follow the instructions. "
         "The result lists the skill's reference files first; a long text comes in parts "
         "(use offset as the closing note says).",
         {"type": "object", "properties": {"name": _NAME, **_PAGING}, "required": ["name"],
          "additionalProperties": False},
         Risk.READ, "skill", _load),
    Tool("skill_read_file", "Read one reference file of a skill, when its instructions "
         "point to it. A long file comes in parts (use offset as the closing note says).",
         {"type": "object",
          "properties": {"name": _NAME,
                         "path": {"type": "string", "minLength": 1, "maxLength": 255,
                                  "description": "Relative path inside the skill folder."},
                         **_PAGING},
          "required": ["name", "path"], "additionalProperties": False},
         Risk.READ, "skill", _read_file),
)
