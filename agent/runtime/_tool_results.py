"""Save and frame tool outcomes, including outcomes reconstructed after a stop."""

from django.utils import timezone

from agent.llm.types import ToolResultBlock
import re

from agent.prompts.system import SKILL_OUTPUT_NOTICE, TOOL_OUTPUT_NOTICE
from agent.runtime.limits import truncate_result
from agent.tools.base import render_content
from agent.runtime.events import EventWriter


# Any spelling of the skill delimiter inside a result is defused, so neither skill text nor
# data can close the skill block or pose as one.
_TOOL_TAG = re.compile(r'<(\s*/?\s*tool_output)', re.IGNORECASE)
_SKILL_TAG = re.compile(r'<(\s*/?\s*skill_instructions)', re.IGNORECASE)


def wrap(tool_use_id, text, is_error, source=''):
    """Delimit a result. Only a successful result of a skill tool is instruction (staff-written
    text); everything else, and every error, stays data."""
    text = text.replace('</tool_output>', '&lt;/tool_output&gt;')
    text = _SKILL_TAG.sub(r'&lt;\1', _TOOL_TAG.sub(r'&lt;\1', text))
    if source == 'skill' and not is_error:
        return ToolResultBlock(tool_use_id, f'{SKILL_OUTPUT_NOTICE}\n<skill_instructions>\n'
                               f'{text}\n</skill_instructions>', is_error)
    return ToolResultBlock(tool_use_id,
                           f'{TOOL_OUTPUT_NOTICE}\n<tool_output>\n{text}\n</tool_output>', is_error)


def store(row, result, limit):
    text = render_content(result.content)
    row.result = truncate_result(text, limit) if len(text) > limit else result.content
    row.status = 'failed' if result.is_error else 'succeeded'
    row.result_summary = result.summary[:500]
    row.refs = [ref.to_json() for ref in result.refs]
    row.error = result.summary or text if result.is_error else ''
    row.finished_at = timezone.now()
    row.save()


def stop(row, message):
    row.status = 'failed'
    row.error = message
    row.result = message
    row.finished_at = timezone.now()
    row.save(update_fields=['status', 'error', 'result', 'finished_at'])


def emit_end(row, events=None):
    """SPEC 7.7 terminal outcome, including denied/invalid/never-started calls."""
    summary = row.result_summary
    if row.status != 'succeeded':
        summary = summary or row.error or row.decision_reason
    (events or EventWriter(row.run_id)).emit(
        'tool.end', tool_call_id=row.id, status=row.status, summary=summary,
        refs=row.refs, is_error=row.status != 'succeeded')
