"""Save and frame tool outcomes, including outcomes reconstructed after a stop."""

from django.utils import timezone

from agent.llm.types import ToolResultBlock
from agent.prompts.system import TOOL_OUTPUT_NOTICE
from agent.runtime.limits import truncate_result
from agent.tools.base import render_content


def wrap(tool_use_id, text, is_error):
    text = text.replace('</tool_output>', '&lt;/tool_output&gt;')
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
