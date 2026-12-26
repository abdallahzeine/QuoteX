import { cleanup, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import AgentChatPage from './pages/AgentChatPage'
import AgentSettingsPage from './pages/AgentSettingsPage'
import { ToolCallDetails } from './components/AgentToolDetails'
import { body, call, chatHandlers, connection, conversation, httpError, providers, renderPage,
  run, server, settings, wire } from './testSupport'

let transport: ReturnType<typeof wire> | undefined
afterEach(() => { cleanup(); transport?.restore(); transport = undefined })
const tool = { name: 'quote_delete', description: 'Delete a quote', source: 'erp',
  risk: 'destructive', policy: null as string | null, available: true, reason: '' }
function settingsHandlers() {
  return {
    'GET /api/agent/providers/': () => ({ ...providers, can_manage: true }),
    'GET /api/agent/connections/': () => [connection],
    'GET /api/agent/settings/': () => settings,
    'GET /api/agent/tools/': () => [tool],
    'GET /api/agent/mcp-servers/': () => [server],
    'GET /api/agent/skills/': () => [],
  }
}
it('shows mode default for a null policy, then refreshes catalogue availability after a change', async () => {
  let denied = false
  const save = vi.fn(c => { expect(body(c)).toEqual([{ tool_name: 'quote_delete', rule: 'deny' }]); denied = true; return body(c) })
  transport = wire({ ...settingsHandlers(),
    'GET /api/agent/tools/': () => [{ ...tool, policy: denied ? 'deny' : null,
      available: !denied, reason: denied ? 'Blocked by workspace policy' : '' }],
    'PUT /api/agent/tools/policy/': save })
  renderPage(<AgentSettingsPage />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: /tools and permissions/i }))
  const select = await screen.findByRole('combobox', { name: /policy for quote_delete/i })
  expect(select).toHaveDisplayValue(/mode default/i)
  await user.selectOptions(select, 'deny')
  expect(await screen.findByText(/Blocked by workspace policy/i)).toBeVisible()
  expect(save).toHaveBeenCalledTimes(1)
})
it('picks a model of another connection and sets both connection and model', async () => {
  const save = vi.fn(c => ({ ...conversation, ...body(c) }))
  const other = { ...connection, id: 2, name: 'Cloud', is_default: false,
    models_cache: [{ id: 'cloud-model', label: 'Cloud model', context_window: null }] }
  transport = wire({ ...chatHandlers(), 'GET /api/agent/connections/': () => [connection, other],
    'POST /api/agent/connections/2/models/refresh/': () => other.models_cache,
    'PATCH /api/agent/conversations/7/': save })
  renderPage(<AgentChatPage />)
  const picker = await screen.findByRole('button', { name: /^model local-model/i })
  await waitFor(() => expect(picker).toBeEnabled())
  await userEvent.setup().click(picker)
  await userEvent.setup().click(screen.getByRole('option', { name: 'Cloud model' }))
  await waitFor(() => expect(save).toHaveBeenCalledTimes(1))
  expect(body(save.mock.calls[0][0])).toEqual({ connection: 2, model: 'cloud-model' })
})
it('identifies a removed connection and prevents sending until an enabled one is selected', async () => {
  transport = wire({ ...chatHandlers(),
    'GET /api/agent/conversations/7/': () => ({ ...conversation, connection: null, latest_run: null }) })
  renderPage(<AgentChatPage />)
  await userEvent.setup().type(await screen.findByRole('textbox', { name: /^message input$/i }), 'Review quote')
  expect(screen.getByRole('button', { name: /^send message$/i })).toBeDisabled()
  expect(screen.getByText(/connection was removed/i)).toBeVisible()
})
it('retains pending audit history after cancellation without offering approval actions', async () => {
  transport = wire({ ...chatHandlers({ ...run, status: 'cancelled' }),
    'GET /api/agent/runs/12/events/': () => ({ events: [], status: 'cancelled', next_seq: 0, has_more: false }) })
  renderPage(<AgentChatPage />)
  await userEvent.setup().click(await screen.findByRole('button', { name: /1 tool call/i }))
  expect(await screen.findByRole('button', { name: /cancelled tool: quote_delete/i })).toBeVisible()
  expect(screen.queryByRole('button', { name: /^approve$/i })).toBeNull()
  expect(screen.queryByRole('button', { name: /^deny$/i })).toBeNull()
})
it('discloses provider transmission when editing a connection', async () => {
  transport = wire(settingsHandlers())
  renderPage(<AgentSettingsPage />)
  await userEvent.setup().click(await screen.findByRole('button', { name: /edit.*local model/i }))
  expect(screen.getByText(/conversation content and tool results are sent to this provider/i)).toBeVisible()
})
it.each(['web', 'mcp:warehouse'])('marks live %s tools EXTERNAL with their source and risk', source => {
  renderPage(<ToolCallDetails call={{ ...call, source }} />)
  expect(screen.getByText('EXTERNAL')).toBeVisible()
  expect(screen.getByText(new RegExp(source))).toBeVisible()
  expect(screen.getByText(/destructive/i)).toBeVisible()
})
it('reads saved MCP hints from the serializer env_hint and headers_hint fields', async () => {
  transport = wire({ ...settingsHandlers(), 'GET /api/agent/mcp-servers/3/': () => server })
  renderPage(<AgentSettingsPage />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: /MCP servers/i }))
  await user.click(await screen.findByRole('button', { name: /edit.*warehouse/i }))
  expect(screen.getByText(/Saved environment:.*TOKEN:.*abcd/)).toBeVisible()
  expect(screen.getByText(/Saved headers:.*Authorization:.*abcd/)).toBeVisible()
})
it('clears a provider discovery failure after a successful Retry', async () => {
  let attempts = 0
  transport = wire({ ...settingsHandlers(), 'GET /api/agent/providers/': config => {
    if (++attempts === 1) throw httpError(config, { detail: 'Temporary discovery failure' })
    return { ...providers, can_manage: true }
  } })
  renderPage(<AgentSettingsPage />)
  expect(await screen.findByText(/Temporary discovery failure/)).toBeVisible()
  await userEvent.setup().click(screen.getByRole('button', { name: /^retry$/i }))
  expect(await screen.findByRole('button', { name: /edit.*local model/i })).toBeVisible()
  expect(screen.queryByText(/Temporary discovery failure/)).toBeNull()
  expect(screen.queryByRole('button', { name: /^retry$/i })).toBeNull()
})
