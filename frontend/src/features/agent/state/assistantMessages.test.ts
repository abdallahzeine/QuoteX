import { describe, expect, it } from 'vitest'
import type { ToolCall } from '../api'
import { runEnd, toThreadMessageLike, toThreadEntries } from './assistantMessages'

const display = (seq: number, role: string, text: string) => ({ seq, role, text, usage: undefined })
const tool = (id: number, extra: Partial<ToolCall> = {}): ToolCall => ({ id, name: `tool_${id}`, status: 'succeeded', ...extra })
const audit = (...calls: ToolCall[]) => new Map(calls.map(c => [c.id, c]))

describe('toThreadEntries', () => {
  it('attaches tool calls to the assistant message named by message_seq, ordered by id', () => {
    const entries = toThreadEntries(
      [display(1, 'user', 'Hi'), display(2, 'assistant', 'First'), display(3, 'assistant', 'Second')],
      audit(tool(12, { message_seq: 2 }), tool(10, { message_seq: 2 }), tool(11, { message_seq: 3 })),
    )
    expect(entries.map(e => [e.seq, e.role, e.calls.map(c => c.id)])).toEqual([
      [1, 'user', []], [2, 'assistant', [10, 12]], [3, 'assistant', [11]],
    ])
  })
  it('keeps an assistant message that has tool calls but no text', () => {
    const entries = toThreadEntries([display(2, 'assistant', '')], audit(tool(5, { message_seq: 2 })))
    expect(entries).toHaveLength(1)
    expect(entries[0]).toMatchObject({ seq: 2, role: 'assistant', text: '' })
    expect(entries[0].calls.map(c => c.id)).toEqual([5])
  })
  it('drops empty messages without tool calls, such as tool-result carriers', () => {
    expect(toThreadEntries([display(3, 'user', ''), display(4, 'assistant', '')], audit())).toEqual([])
  })
  it('puts a live tool call without message_seq on the latest assistant message', () => {
    const entries = toThreadEntries([display(1, 'user', 'Go'), display(2, 'assistant', 'Working')], audit(tool(7, { status: 'running' })))
    expect(entries.at(-1)?.calls.map(c => c.id)).toEqual([7])
  })
  it('creates an assistant entry when a call names a message that is not displayed yet', () => {
    const entries = toThreadEntries([display(1, 'user', 'Go')], audit(tool(8, { message_seq: 2 })))
    expect(entries.map(e => [e.seq, e.role, e.text])).toEqual([[1, 'user', 'Go'], [2, 'assistant', '']])
    expect(entries[1].calls.map(c => c.id)).toEqual([8])
  })
})

describe('toThreadMessageLike', () => {
  it('maps text first, then one tool-call part per call with its audit id as toolCallId', () => {
    const like = toThreadMessageLike({ seq: 2, role: 'assistant', text: 'Done', calls: [tool(9, { arguments: { quote_id: 4 }, status: 'failed', error: 'No' })] }, false)
    expect(like.id).toBe('message-2')
    expect(like.role).toBe('assistant')
    expect(like.content).toEqual([
      { type: 'text', text: 'Done' },
      expect.objectContaining({ type: 'tool-call', toolCallId: '9', toolName: 'tool_9', args: { quote_id: 4 }, isError: true }),
    ])
  })
  it('omits the text part for an empty message and ignores non-object arguments', () => {
    const like = toThreadMessageLike({ seq: 2, role: 'assistant', text: '', calls: [tool(9, { arguments: 'raw' })] }, false)
    expect(like.content).toEqual([expect.objectContaining({ type: 'tool-call', args: {} })])
  })
  it('keeps user messages as plain text', () => {
    expect(toThreadMessageLike({ seq: 1, role: 'user', text: 'Hello', calls: [] }, false)).toMatchObject({ role: 'user', content: [{ type: 'text', text: 'Hello' }] })
  })
  it('marks only the last assistant message of an active run as running', () => {
    const entry = { seq: 2, role: 'assistant' as const, text: 'x', calls: [] }
    expect(toThreadMessageLike(entry, true).status).toEqual({ type: 'running' })
    expect(toThreadMessageLike(entry, false).status).toEqual({ type: 'complete', reason: 'unknown' })
  })
  it('records a result only for finished calls, so open calls stay open', () => {
    const calls = ['pending_approval', 'approved', 'running', 'queued', 'succeeded', 'failed', 'denied']
      .map((status, i) => tool(i + 1, { status, result: status === 'succeeded' ? { ok: true } : undefined }))
    const parts = toThreadMessageLike({ seq: 2, role: 'assistant', text: '', calls }, false).content as unknown as { result?: unknown; isError?: boolean }[]
    expect(parts.map(p => 'result' in p)).toEqual([false, false, false, false, true, true, true])
    expect(parts[4].result).toEqual({ ok: true })
    expect(parts.map(p => p.isError)).toEqual([undefined, undefined, undefined, undefined, undefined, true, true])
  })
  it('marks a message that waits for an approval as requires-action, even while the run is active', () => {
    const entry = { seq: 2, role: 'assistant' as const, text: 'x', calls: [tool(1, { status: 'pending_approval' })] }
    expect(toThreadMessageLike(entry, true).status).toEqual({ type: 'requires-action', reason: 'tool-calls' })
  })
  it('shows calls left open by a run that has ended as cancelled or failed, not as waiting', () => {
    const entry = { seq: 2, role: 'assistant' as const, text: '', calls: [tool(1, { status: 'pending_approval' })] }
    expect(toThreadMessageLike(entry, false, runEnd('cancelled')).status).toEqual({ type: 'incomplete', reason: 'cancelled' })
    expect(toThreadMessageLike(entry, false, runEnd('failed')).status).toEqual({ type: 'incomplete', reason: 'error' })
    expect(toThreadMessageLike(entry, false, runEnd('interrupted')).status).toEqual({ type: 'incomplete', reason: 'error' })
    expect(toThreadMessageLike(entry, false, runEnd('completed')).status).toEqual({ type: 'complete', reason: 'unknown' })
    expect(toThreadMessageLike({ ...entry, calls: [tool(1)] }, false, runEnd('cancelled')).status).toEqual({ type: 'complete', reason: 'unknown' })
  })
})
