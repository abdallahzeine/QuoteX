import { describe, expect, it } from 'vitest'
import { initialRunState, runReducer } from './runReducer'
import { event, eventPage, usage } from '../testSupport'

// The minimal view contract is documented in the Phase 9 report; internals are free.
const apply = (events: ReturnType<typeof event>[], status = 'running') =>
  ({ type: 'batch' as const, runId: 12, ...eventPage(events, status) })

describe('persisted v1 events to rendered run state', () => {
  it('orders a batch, advances cursor and is idempotent on replay without mutating input', () => {
    const initial = initialRunState(12)
    const before = structuredClone(initial)
    const batch = apply([event(3, 'text.delta', { text: 'answer' }), event(1, 'run.status', { status: 'running' }),
      event(2, 'message.start', { seq: 2, role: 'assistant' })])
    const state = runReducer(initial, batch)
    expect(state.messages).toEqual([expect.objectContaining({ seq: 2, text: 'answer' })])
    expect(state.cursor).toBe(3)
    expect(runReducer(state, batch)).toEqual(state)
    expect(initial).toEqual(before)
  })
  it('keeps multiple assistant sequences and audit ids distinct even for the same tool', () => {
    const state = runReducer(initialRunState(12), apply([
      event(1, 'message.start', { seq: 2, role: 'assistant' }), event(2, 'text.delta', { text: 'First' }),
      event(3, 'message.end', { seq: 2, usage }),
      event(4, 'tool.start', { tool_call_id: 91, name: 'quote_get', source: 'erp', risk: 'read', arguments: { quote_id: 9 } }),
      event(5, 'tool.end', { tool_call_id: 91, status: 'succeeded', summary: 'Found', refs: [], is_error: false }),
      event(6, 'message.start', { seq: 4, role: 'assistant' }), event(7, 'text.delta', { text: 'Second' }),
      event(8, 'message.end', { seq: 4, usage }),
      event(9, 'tool.approval_required', { tool_call_id: 92, name: 'quote_delete', risk: 'destructive', arguments: { quote_id: 9 }, reason: 'Approval required' }),
    ]))
    expect(state.messages.map((m: { seq: number; text: string }) => [m.seq, m.text])).toEqual([[2, 'First'], [4, 'Second']])
    expect(state.toolCalls).toEqual(expect.arrayContaining([
      expect.objectContaining({ id: 91, status: 'succeeded' }), expect.objectContaining({ id: 92, status: 'pending_approval' }),
    ]))
    expect(state.messages[0].usage).toEqual(usage)
  })
  it('replaces an abandoned partial when a retry starts the same message seq', () => {
    const state = runReducer(initialRunState(12), apply([
      event(1, 'message.start', { seq: 2, role: 'assistant' }), event(2, 'text.delta', { text: 'abandoned' }),
      event(3, 'run.error', { message: 'Retrying', retryable: true }),
      event(4, 'message.start', { seq: 2, role: 'assistant' }), event(5, 'text.delta', { text: 'replacement' }),
      event(6, 'message.end', { seq: 2, usage }),
    ]))
    expect(state.messages.map((m: { text: string }) => m.text)).toEqual(['replacement'])
  })
  it('preserves compaction/error and final envelope without treating usage as a second message', () => {
    const state = runReducer(initialRunState(12), apply([
      event(1, 'context.compacted', { upto_seq: 20 }), event(2, 'run.error', { message: 'Budget exceeded', retryable: false }),
      event(3, 'run.status', { status: 'failed' }),
    ], 'failed'))
    expect(state).toMatchObject({ status: 'failed', compactedUptoSeq: 20, error: 'Budget exceeded', cursor: 3 })
    expect(state.messages).toHaveLength(0)
  })
  it('resets across run ids and rejects a stale batch from the previous run', () => {
    const old = runReducer(initialRunState(12), apply([event(1, 'message.start', { seq: 2, role: 'assistant' })]))
    const reset = runReducer(old, { type: 'reset', runId: 13 })
    expect(reset).toEqual(initialRunState(13))
    expect(runReducer(reset, apply([event(2, 'text.delta', { text: 'stale' })]))).toEqual(reset)
  })
  it.each([undefined, 0, 2, '1'])('ignores unsupported payload version %s while consuming its cursor', v => {
    const state = runReducer(initialRunState(12), apply([event(1, 'message.start', { seq: 2, role: 'assistant', v }),
      event(2, 'text.delta', { text: 'unsafe', v })]))
    expect(state.messages).toHaveLength(0)
    expect(state.cursor).toBe(2)
  })
  it('ignores malformed and future events safely, and accepts the next valid message', () => {
    const state = runReducer(initialRunState(12), apply([event(1, 'future.event'),
      event(2, 'text.delta', { text: { bad: true } }), event(3, 'message.start', { seq: 2, role: 'assistant' }),
      event(4, 'text.delta', { text: 'valid' })]))
    expect(state.messages.map((m: { text: string }) => m.text)).toEqual(['valid'])
  })
})
