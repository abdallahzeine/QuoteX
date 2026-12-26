import { cleanup, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AgentChatPage from './AgentChatPage'
import { body, call, chatHandlers, conversation, deferred, event, eventPage, httpError, message,
  page, providers, renderPage, run, urlOf, usage, wire, connection } from '../testSupport'

let transport: ReturnType<typeof wire>
afterEach(() => { cleanup(); transport?.restore() })
const mount = (handlers: Parameters<typeof wire>[0] = chatHandlers(), path?: string) => {
  transport = wire(handlers); return renderPage(<AgentChatPage />, path)
}

describe('chat HTTP and accessible interactions', () => {
  it.each([false, true])('uses providers.can_manage for the no-connections guidance (staff=%s)', async staff => {
    mount({ ...chatHandlers(), 'GET /api/agent/providers/': () => ({ ...providers, can_manage: staff }),
      'GET /api/agent/connections/': () => [] })
    if (staff) expect(await screen.findByRole('link', { name: /connection|settings/i })).toHaveAttribute('href', '/agent/settings/')
    else { expect(await screen.findByText(/administrator/i)).toBeVisible(); expect(screen.queryByRole('link', { name: /add.*connection/i })).toBeNull() }
  })
  it('selects newest at /agent/ and loads every page of canonical history', async () => {
    const after: number[] = []
    mount({ ...chatHandlers(), 'GET /api/agent/conversations/7/messages/': c => {
      const cursor = Number(urlOf(c).query.get('after') ?? 0); after.push(cursor)
      return cursor === 0 ? { results: Array.from({ length: 50 }, (_, i) => message(i + 1, `History ${i + 1}`)), has_more: true, next_seq: 50 }
        : { results: [message(51, 'Last history')], has_more: false, next_seq: 51 }
    } }, '/agent/')
    expect(await screen.findByText('Last history')).toBeVisible()
    expect(after).toEqual([0, 50])
    expect(screen.getByText('History 1')).toBeVisible()
  })
  it('recovers pending approvals from latest_run on reload without localStorage', async () => {
    mount(chatHandlers(run))
    expect(await screen.findByRole('button', { name: /^approve$/i })).toBeVisible()
    const user = userEvent.setup()
    transport.restore()
    const decide = vi.fn(c => { expect(body(c)).toEqual([{ tool_call_id: 91, decision: 'approve', remember: true, reason: '' }]); return { ...run, status: 'queued', pending_approvals: [] } })
    transport = wire({ ...chatHandlers(run), 'POST /api/agent/runs/12/approvals/': decide })
    await user.click(screen.getByRole('checkbox', { name: /always allow|remember/i }))
    await user.click(screen.getByRole('button', { name: /^approve$/i }))
    await waitFor(() => expect(decide).toHaveBeenCalledTimes(1))
  })
  it('denies with an optional reason through the decision-list API', async () => {
    const decide = vi.fn(c => { expect(body(c)).toEqual([{ tool_call_id: 91, decision: 'deny', remember: false, reason: 'Wrong quote' }]); return { ...run, pending_approvals: [] } })
    mount({ ...chatHandlers(run), 'POST /api/agent/runs/12/approvals/': decide })
    const user = userEvent.setup()
    await user.type(await screen.findByRole('textbox', { name: /reason/i }), 'Wrong quote')
    await user.click(screen.getByRole('button', { name: /^deny$/i }))
    await waitFor(() => expect(decide).toHaveBeenCalledTimes(1))
  })
  it.each(['queued', 'running', 'awaiting_approval'])('shows Stop and prevents sending while %s', async status => {
    const cancel = vi.fn(() => ({ ...run, status, cancel_requested: true }))
    mount({ ...chatHandlers({ ...run, status }), 'POST /api/agent/runs/12/cancel/': cancel })
    const stop = await screen.findByRole('button', { name: /^stop generating$/i })
    expect(screen.queryByRole('button', { name: /^send message$/i })).toBeNull()
    await userEvent.setup().click(stop)
    await waitFor(() => expect(cancel).toHaveBeenCalledTimes(1))
  })
  it.each(['failed', 'interrupted'])('offers Resume after reload for %s', async status => {
    const resume = vi.fn(() => ({ ...run, status: 'queued', pending_approvals: [] }))
    mount({ ...chatHandlers({ ...run, status, pending_approvals: [], error: 'Provider unavailable' }),
      'POST /api/agent/runs/12/resume/': resume })
    await userEvent.setup().click(await screen.findByRole('button', { name: /resume/i }))
    await waitFor(() => expect(resume).toHaveBeenCalledTimes(1))
  })
  it('rejects whitespace, prevents duplicate sends and retains the draft after failure', async () => {
    const pending = deferred<unknown>()
    const send = vi.fn(c => { expect(body(c)).toEqual({ text: 'Review this' }); return pending.promise })
    mount({ ...chatHandlers(), 'POST /api/agent/conversations/7/messages/': send })
    const user = userEvent.setup()
    const draft = await screen.findByRole('textbox', { name: /^message input$/i })
    await user.type(draft, '   ')
    expect(screen.getByRole('button', { name: /^send message$/i })).toBeDisabled()
    await user.clear(draft); await user.type(draft, 'Review this')
    await user.dblClick(screen.getByRole('button', { name: /^send message$/i }))
    expect(send).toHaveBeenCalledTimes(1)
    const config = transport.requests.mock.calls.find(([c]) => c.method === 'post')![0]
    pending.reject(httpError(config, { detail: 'Provider unavailable' }))
    expect(await screen.findByText(/Provider unavailable/i)).toBeVisible()
    expect(draft).toHaveValue('Review this')
  })
  it('persists composer model/mode/thinking choices; no connection or memory control', async () => {
    const patch = vi.fn(c => ({ ...conversation, ...body(c) }))
    mount({ ...chatHandlers(), 'PATCH /api/agent/conversations/7/': patch })
    const user = userEvent.setup()
    expect(await screen.findByRole('button', { name: /^model local-model/i })).toHaveTextContent('local-model')
    expect(screen.queryByRole('combobox', { name: /connection/i })).toBeNull()
    expect(screen.queryByRole('checkbox', { name: /memory/i })).toBeNull()
    await user.selectOptions(screen.getByRole('combobox', { name: /permission mode/i }), 'ask')
    await user.selectOptions(screen.getByRole('combobox', { name: /thinking/i }), 'high')
    await waitFor(() => {
      const updates = patch.mock.calls.map(([c]) => body(c))
      expect(updates).toEqual(expect.arrayContaining([expect.objectContaining({ permission_mode: 'ask' }), expect.objectContaining({ thinking: 'high' })]))
    })
  })
  it('uses cached model metadata without refreshing it on every chat visit', async () => {
    const refresh = vi.fn(() => connection.models_cache)
    mount({ ...chatHandlers(), 'GET /api/agent/providers/': () => ({ ...providers, can_manage: true }),
      'POST /api/agent/connections/1/models/refresh/': refresh })
    await screen.findByRole('button', { name: /^model local-model/i })
    expect(refresh).not.toHaveBeenCalled()
  })
  it.each([false, true])('only fetches missing model metadata when permitted (staff=%s)', async staff => {
    const refresh = vi.fn(() => connection.models_cache)
    mount({ ...chatHandlers(), 'GET /api/agent/providers/': () => ({ ...providers, can_manage: staff }),
      'GET /api/agent/connections/': () => [{ ...connection, models_cache: [] }],
      'POST /api/agent/connections/1/models/refresh/': refresh })
    await screen.findByRole('button', { name: /^model local-model/i })
    if (staff) {
      await screen.findByRole('combobox', { name: /thinking/i })
      expect(refresh).toHaveBeenCalledTimes(1)
    } else expect(refresh).not.toHaveBeenCalled()
  })
  it.each([0, 1])('uses thinking budget presets and enriches only old llama.cpp metadata (version=%s)', async version => {
    const presets = { off: 0, low: 512, medium: 2048, high: 8192, max: -1 }
    const updated = { ...connection.models_cache[0], thinking: Object.keys(presets), details: {
      owned_by: 'llamacpp', thinking_style: 'llamacpp_budget', thinking_budget_presets: presets,
      llamacpp: { thinking_controls_version: 1 },
    } }
    const cached = version ? updated : { ...connection.models_cache[0], thinking: [], details: { owned_by: 'llamacpp' } }
    const refresh = vi.fn(() => [updated])
    const patch = vi.fn(c => ({ ...conversation, ...body(c) }))
    mount({ ...chatHandlers(), 'GET /api/agent/providers/': () => ({ ...providers, can_manage: true }),
      'GET /api/agent/connections/': () => [{ ...connection, models_cache: [cached] }],
      'POST /api/agent/connections/1/models/refresh/': refresh, 'PATCH /api/agent/conversations/7/': patch })
    const select = await screen.findByRole('combobox', { name: /thinking/i })
    expect(refresh).toHaveBeenCalledTimes(version ? 0 : 1)
    expect(within(select).getAllByRole('option').map(o => o.textContent)).toEqual(['Default', 'Off', 'Low', 'Medium', 'High', 'Max'])
    await userEvent.setup().selectOptions(select, 'max')
    await waitFor(() => expect(body(patch.mock.calls[0][0])).toEqual({ thinking: 'max' }))
    await waitFor(() => expect(select).toHaveAttribute('title', 'Unlimited thinking budget'))
  })
  it('searches and creates a conversation through the existing list/create contracts', async () => {
    const create = vi.fn(() => conversation)
    const list = vi.fn<Parameters<typeof wire>[0][string]>(() => page([conversation]))
    mount({ ...chatHandlers(), 'GET /api/agent/conversations/': list, 'POST /api/agent/conversations/': create })
    const user = userEvent.setup()
    await user.type(await screen.findByRole('searchbox', { name: /search.*conversation/i }), 'Acme')
    await waitFor(() => expect(list.mock.calls.some(([c]) => urlOf(c).query.get('search') === 'Acme')).toBe(true))
    await user.click(screen.getByRole('button', { name: /new.*conversation|new chat/i }))
    await waitFor(() => expect(create).toHaveBeenCalledTimes(1))
  })
  it('requires delete confirmation and permits cancellation without a request', async () => {
    const remove = vi.fn(() => null)
    mount({ ...chatHandlers(), 'DELETE /api/agent/conversations/7/': remove })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /delete.*conversation|delete.*Quote review/i }))
    expect(remove).not.toHaveBeenCalled()
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /cancel/i }))
    expect(remove).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: /delete.*conversation|delete.*Quote review/i }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /^delete$/i }))
    await waitFor(() => expect(remove).toHaveBeenCalledTimes(1))
  })
  it('keeps a draft per conversation when switching and restores it on the way back', async () => {
    const other = { ...conversation, id: 8, title: 'Second chat' }
    mount({ ...chatHandlers(), 'GET /api/agent/conversations/': () => page([conversation, other]),
      'GET /api/agent/conversations/8/': () => ({ ...other, latest_run: null }),
      'GET /api/agent/conversations/8/messages/': () => ({ results: [], has_more: false, next_seq: 0 }) })
    const user = userEvent.setup()
    const input = await screen.findByRole('textbox', { name: /^message input$/i })
    await waitFor(() => expect(input).toBeEnabled())
    await user.type(input, 'Draft for 7')
    await user.click(screen.getByRole('button', { name: 'Second chat' }))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Second chat' })).toBeVisible())
    expect(screen.getByRole('textbox', { name: /^message input$/i })).toHaveValue('')
    await user.click(screen.getByRole('button', { name: 'Quote review' }))
    await waitFor(() => expect(screen.getByRole('textbox', { name: /^message input$/i })).toHaveValue('Draft for 7'))
  })
  it('loads the selected conversation even when it is not newest', async () => {
    mount({ ...chatHandlers(), 'GET /api/agent/conversations/': () => page([
      { ...conversation, id: 8, title: 'Newer conversation' }, conversation,
    ]), 'GET /api/agent/conversations/7/messages/': () => ({ results: [message(1, 'Selected history')], has_more: false, next_seq: 1 }) })
    expect(await screen.findByText('Selected history')).toBeVisible()
  })
  it('renames and archives with PATCH while leaving history and owner fields out', async () => {
    const patch = vi.fn(c => ({ ...conversation, ...body(c) }))
    mount({ ...chatHandlers(), 'PATCH /api/agent/conversations/7/': patch })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /rename.*conversation|rename.*Quote review/i }))
    const title = screen.getByRole('textbox', { name: /title|conversation name/i })
    await user.clear(title); await user.type(title, 'Reviewed quote')
    await user.click(screen.getByRole('button', { name: /save|^rename$/i }))
    await waitFor(() => expect(patch).toHaveBeenCalled())
    expect(body(patch.mock.calls[0][0])).toEqual({ title: 'Reviewed quote' })
    await user.click(screen.getByRole('button', { name: /archive.*conversation|archive.*quote/i }))
    await waitFor(() => expect(patch.mock.calls.some(([c]) => body(c).archived === true)).toBe(true))
  })
  it('reconciles cached assistant text and tool audit ids with replay, with no raw tool-result prose', async () => {
    const audit = { ...call, status: 'succeeded', result_summary: 'Deleted quote', result: { deleted: true },
      refs: [{ kind: 'quote', id: 9, label: 'Q-9', url: '/quotes/9/' }] }
    mount({ ...chatHandlers({ ...run, status: 'completed', pending_approvals: [] }),
      'GET /api/agent/conversations/7/messages/': () => ({ results: [
        { ...message(2, 'Finished once'), content: [{ type: 'text', text: 'Finished once' },
          { type: 'tool_use', id: call.tool_use_id, name: call.name, input: call.arguments }], tool_calls: [audit] },
        { ...message(3, '', 'user'), content: [{ type: 'tool_result', tool_use_id: call.tool_use_id, content: '{"deleted":true}', is_error: false }] },
      ], has_more: false, next_seq: 3 }),
      'GET /api/agent/runs/12/events/': () => eventPage([
        event(1, 'message.start', { seq: 2, role: 'assistant' }), event(2, 'text.delta', { text: 'Finished once' }),
        event(3, 'message.end', { seq: 2, usage }), event(4, 'tool.end', { tool_call_id: 91, status: 'succeeded', summary: 'Deleted quote', refs: audit.refs, is_error: false }),
      ], 'completed'),
    })
    expect(await screen.findAllByText('Finished once')).toHaveLength(1)
    expect(screen.queryByText('{"deleted":true}')).toBeNull()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: /1 tool call/i }))
    await user.click(screen.getByRole('button', { name: /quote_delete/i }))
    expect(screen.getByText(/quote_id/)).toBeVisible()
    expect(screen.getByRole('link', { name: 'Q-9' })).toHaveAttribute('href', '/quotes/9/')
    // Usage is canonical message usage, not message + run + cached-token counters.
    expect(screen.getByLabelText(/conversation.*usage|token.*usage/i)).toHaveTextContent('120')
    expect(screen.getByLabelText(/conversation.*usage|token.*usage/i)).toHaveTextContent('20')
  })
  it('shows loading then a retryable load error', async () => {
    const pending = deferred<unknown>(); let retry = false
    mount({ ...chatHandlers(), 'GET /api/agent/conversations/7/messages/': c => {
      if (retry) return { results: [message(1, 'Recovered')], has_more: false, next_seq: 1 }
      void c; return pending.promise
    } })
    expect(await screen.findByRole('status')).toBeVisible()
    const config = transport.requests.mock.calls.find(([c]) => urlOf(c).path.endsWith('/messages/'))![0]
    pending.reject(httpError(config, { detail: 'History unavailable' }))
    expect(await screen.findByText(/History unavailable/i)).toBeVisible()
    retry = true
    await userEvent.setup().click(screen.getByRole('button', { name: /retry/i }))
    expect(await screen.findByText('Recovered')).toBeVisible()
  })
})
