import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useRunStream } from './useRunStream'
import { deferred, event, eventPage, flush, httpError, urlOf, wire } from '../testSupport'

let transport: ReturnType<typeof wire>
beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { cleanup(); transport?.restore(); vi.useRealTimers() })
const tick = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms) }); await flush() }

describe('useRunStream persisted polling', () => {
  it('starts at zero, uses next_seq on reload cursor, and does not duplicate replayed text', async () => {
    transport = wire({ 'GET /api/agent/runs/12/events/': c => {
      expect(urlOf(c).query.get('after')).toBe('0')
      return eventPage([event(1, 'message.start', { seq: 2, role: 'assistant' }), event(2, 'text.delta', { text: 'Hello' })])
    } })
    const first = renderHook(() => useRunStream(12))
    await flush()
    expect(first.result.current.state.cursor).toBe(2)
    first.unmount()
    transport.restore()
    transport = wire({ 'GET /api/agent/runs/12/events/': c => {
      expect(urlOf(c).query.get('after')).toBe('2')
      return eventPage([], 'completed', false, 2)
    } })
    const reload = renderHook(() => useRunStream(12, { after: 2 }))
    await flush()
    expect(reload.result.current.state.cursor).toBe(2)
    expect(reload.result.current.state.messages).toHaveLength(0)
    await tick(2000)
    expect(transport.requests).toHaveBeenCalledTimes(1)
  })
  it.each([['running', 400], ['awaiting_approval', 1500], ['queued', 400]] as const)(
    'continues %s at %dms with a monotonic cursor', async (status, interval) => {
      transport = wire({ 'GET /api/agent/runs/12/events/': () => eventPage([], status) })
      renderHook(() => useRunStream(12))
      await flush()
      expect(transport.requests).toHaveBeenCalledTimes(1)
      await tick(interval - 1)
      expect(transport.requests).toHaveBeenCalledTimes(1)
      await tick(1)
      expect(transport.requests).toHaveBeenCalledTimes(2)
    })
  it.each(['completed', 'failed', 'cancelled', 'interrupted'])('drains capped pages before stopping on %s', async status => {
    transport = wire({ 'GET /api/agent/runs/12/events/': c => {
      const after = Number(urlOf(c).query.get('after'))
      if (!after) return eventPage([
        event(1, 'message.start', { seq: 2, role: 'assistant' }),
        ...Array.from({ length: 499 }, (_, i) => event(i + 2, 'text.delta', { text: '.' })),
      ], status, true)
      expect(after).toBe(500)
      return eventPage([event(501, 'text.delta', { text: 'final answer' }), event(502, 'message.end', { seq: 2, usage: {} })], status)
    } })
    const { result } = renderHook(() => useRunStream(12))
    await flush(); await tick(1500)
    expect(result.current.state.messages[0].text).toContain('final answer')
    expect(result.current.state.cursor).toBe(502)
    expect(transport.requests).toHaveBeenCalledTimes(2)
    await tick(10000)
    expect(transport.requests).toHaveBeenCalledTimes(2)
  })
  it('backs off a transient failure and exposes immediate retry without losing the cursor', async () => {
    let count = 0
    transport = wire({ 'GET /api/agent/runs/12/events/': c => {
      count++
      if (count <= 2) throw httpError(c)
      expect(urlOf(c).query.get('after')).toBe('8')
      return eventPage([], 'completed', false, 8)
    } })
    const { result } = renderHook(() => useRunStream(12, { after: 8 }))
    await flush()
    expect(result.current.error).toBeTruthy()
    await tick(400)
    expect(count).toBe(1)
    await tick(600)
    expect(count).toBe(2)
    act(() => result.current.retry())
    await flush()
    expect(count).toBe(3)
    expect(result.current.error).toBeFalsy()
  })
  it('never overlaps requests even if retry is clicked while a request is unresolved', async () => {
    const pending = deferred<ReturnType<typeof eventPage>>()
    transport = wire({ 'GET /api/agent/runs/12/events/': () => pending.promise })
    const { result } = renderHook(() => useRunStream(12))
    await flush(); await tick(10000)
    act(() => { result.current.retry(); result.current.retry() })
    await flush()
    expect(transport.requests).toHaveBeenCalledTimes(1)
    pending.resolve(eventPage([], 'completed'))
    await flush()
  })
  it('aborts on run switch and unmount and ignores a late old-run response', async () => {
    const old = deferred<ReturnType<typeof eventPage>>()
    transport = wire({
      'GET /api/agent/runs/12/events/': () => old.promise,
      'GET /api/agent/runs/13/events/': () => eventPage([], 'completed'),
    })
    const hook = renderHook(({ id }) => useRunStream(id), { initialProps: { id: 12 } })
    await flush()
    const signal = transport.requests.mock.calls[0][0].signal
    hook.rerender({ id: 13 }); await flush()
    expect(signal?.aborted).toBe(true)
    old.resolve(eventPage([event(1, 'message.start', { seq: 2, role: 'assistant' }), event(2, 'text.delta', { text: 'STALE' })]))
    await flush()
    expect(hook.result.current.state.runId).toBe(13)
    expect(hook.result.current.state.messages).toHaveLength(0)
    hook.unmount(); await tick(5000)
    expect(transport.requests).toHaveBeenCalledTimes(2)
  })
  it('aborts an in-flight request on unmount and does not schedule its next poll', async () => {
    const pending = deferred<ReturnType<typeof eventPage>>()
    transport = wire({ 'GET /api/agent/runs/12/events/': () => pending.promise })
    const hook = renderHook(() => useRunStream(12)); await flush()
    const signal = transport.requests.mock.calls[0][0].signal
    hook.unmount()
    expect(signal?.aborted).toBe(true)
    pending.resolve(eventPage()); await flush(); await tick(5000)
    expect(transport.requests).toHaveBeenCalledTimes(1)
  })
  it('does not request anything with no run selected', async () => {
    transport = wire({})
    renderHook(() => useRunStream(null)); await flush(); await tick(5000)
    expect(transport.requests).not.toHaveBeenCalled()
  })
  it('does not append history twice when a batch is repeated', async () => {
    const repeated = eventPage([event(1, 'message.start', { seq: 2, role: 'assistant' }),
      event(2, 'text.delta', { text: 'Only once' })])
    transport = wire({ 'GET /api/agent/runs/12/events/': () => repeated })
    const { result } = renderHook(() => useRunStream(12))
    await flush(); await tick(400)
    expect(result.current.state.messages.map((m: { text: string }) => m.text)).toEqual(['Only once'])
    expect(result.current.state.cursor).toBe(2)
  })
})
