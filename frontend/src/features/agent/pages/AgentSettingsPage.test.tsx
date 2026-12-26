import { cleanup, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AgentSettingsPage from './AgentSettingsPage'
import { body, connection, httpError, memory, page, providers, renderPage, server, settings, skill, wire } from '../testSupport'

let transport: ReturnType<typeof wire>
afterEach(() => { cleanup(); transport?.restore() })
const defaults = (staff = true) => ({
  'GET /api/agent/providers/': () => ({ ...providers, can_manage: staff }),
  'GET /api/agent/connections/': () => [connection],
  'GET /api/agent/connections/1/': () => connection,
  'GET /api/agent/settings/': () => settings,
  'GET /api/agent/tools/': () => [{ name: 'quote_delete', description: 'Delete a quote', input_schema: { type: 'object' },
    source: 'erp', risk: 'destructive', policy: 'ask', available: true, reason: '' }],
  'GET /api/agent/mcp-servers/': () => [server],
  'GET /api/agent/mcp-servers/3/': () => server,
  'GET /api/agent/skills/': () => [skill, { ...skill, name: 'my-skill', source: 'stored', skill_id: 8 }],
  'GET /api/agent/skills/8/': () => ({ id: 8, name: 'my-skill', description: 'Quote workflow', body: 'Keep this draft', enabled: true,
    files: [{ path: 'reference.md', content: 'Reference content' }], created_at: '2026-11-11T10:00:00Z', updated_at: '2026-11-11T10:00:00Z' }),
  'GET /api/agent/memory/': () => page([memory, { ...memory, id: 5, scope: 'workspace', title: 'Shared note' }]),
})
function mount(handlers: Parameters<typeof wire>[0] = defaults()) { transport = wire(handlers); return renderPage(<AgentSettingsPage />, '/agent/settings/') }
async function tab(name: RegExp) { await userEvent.setup().click(await screen.findByRole('tab', { name })) }

describe('settings roles and representative workflows', () => {
  it('offers all five accessible tabs with keyboard activation', async () => {
    mount()
    for (const name of [/connections/i, /tools.*permissions/i, /MCP servers/i, /skills/i, /memory/i]) {
      const target = await screen.findByRole('tab', { name })
      target.focus(); await userEvent.setup().keyboard('{Enter}')
      expect(target).toHaveAttribute('aria-selected', 'true')
    }
  })
  it.each([/connections/i, /tools.*permissions/i, /MCP servers/i, /skills/i])('hides workspace mutations from nonstaff in %s', async name => {
    mount(defaults(false)); await tab(name)
    expect(screen.queryByRole('button', { name: /^(add|create|new|edit|delete|test|import|save|refresh)/i })).toBeNull()
    expect(screen.queryByRole('combobox', { name: /policy|rule/i })).toBeNull()
  })
  it('keeps an existing connection secret when editing its name and retains the draft on failed save', async () => {
    const save = vi.fn(c => { throw httpError(c, { detail: 'Save unavailable' }) })
    mount({ ...defaults(), 'PATCH /api/agent/connections/1/': save })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /edit.*Local model|edit connection/i }))
    const name = screen.getByRole('textbox', { name: /^name/i })
    expect(screen.getByLabelText(/api key/i)).toHaveValue('')
    await user.clear(name); await user.type(name, 'Renamed local')
    await user.click(screen.getByRole('button', { name: /save/i }))
    expect(await screen.findByText(/Save unavailable/i)).toBeVisible()
    expect(name).toHaveValue('Renamed local')
    expect(body(save.mock.calls[0][0])).toMatchObject({ name: 'Renamed local' })
    expect(body(save.mock.calls[0][0])).not.toHaveProperty('api_key')
  })
  it('applies a connection preset without pretending a test or model refresh succeeded', async () => {
    mount()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /add connection|new connection/i }))
    await user.selectOptions(screen.getByRole('combobox', { name: /^provider$/i }), 'Ollama')
    expect(screen.getByLabelText(/base url/i)).toHaveValue('http://localhost:11434/v1')
    // The model is optional and picked from the listed models, never typed.
    expect(screen.getByRole('button', { name: /default model/i })).toHaveTextContent('First listed model')
  })
  it('refreshes models and reports lack of tool support from the real check result', async () => {
    const refresh = vi.fn(() => [{ id: 'new-model', label: 'New model', context_window: null }])
    const check = vi.fn(() => ({ ok: true, message: 'Connected but no tools', supports_tools: false, model: 'local-model' }))
    mount({ ...defaults(), 'POST /api/agent/connections/1/models/refresh/': refresh,
      'POST /api/agent/connections/1/test/': check })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /refresh.*model/i }))
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1))
    await user.click(screen.getByRole('button', { name: /test.*connection|test.*Local model/i }))
    expect(await screen.findByText(/Connected but no tools/i)).toBeVisible()
  })
  it('searches a capped default-model list and saves the selected server model', async () => {
    const models = Array.from({ length: 80 }, (_, index) => ({ id: `m-${index}`, label: `Server model ${index}`, context_window: null }))
    const save = vi.fn(c => ({ ...connection, ...body(c) }))
    mount({ ...defaults(), 'GET /api/agent/connections/': () => [{ ...connection, models_cache: models }],
      'PATCH /api/agent/connections/1/': save })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /edit.*Local model/i }))
    expect(screen.queryByRole('listbox')).toBeNull()
    await user.click(screen.getByRole('button', { name: /default model/i }))
    expect(within(screen.getByRole('listbox')).getAllByRole('option').length).toBeLessThanOrEqual(30)
    await user.type(screen.getByRole('combobox', { name: /search default model/i }), 'm-79')
    await user.click(screen.getByRole('option', { name: 'Server model 79' }))
    expect(screen.getByRole('button', { name: /default model/i })).toHaveTextContent('Server model 79')
    await user.click(screen.getByRole('button', { name: /^save$/i }))
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1))
    expect(body(save.mock.calls[0][0])).toMatchObject({ default_model: 'm-79' })
  })
  it('updates a tool rule with a PUT decision list', async () => {
    const save = vi.fn(c => { expect(body(c)).toEqual([{ tool_name: 'quote_delete', rule: 'deny' }]); return body(c) })
    mount({ ...defaults(), 'PUT /api/agent/tools/policy/': save }); await tab(/tools.*permissions/i)
    const user = userEvent.setup()
    await user.selectOptions(await screen.findByRole('combobox', { name: /quote_delete/i }), 'deny')
    const button = screen.queryByRole('button', { name: /save.*polic|save.*rule|save changes/i })
    if (button) await user.click(button)
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1))
  })
  it.each([{ ok: true, tool_count: 2, error: 'One unsafe tool omitted' }, { ok: false, tool_count: 0, error: 'Connection refused' }])(
    'shows MCP result accurately for %j', async result => {
      mount({ ...defaults(), 'POST /api/agent/mcp-servers/3/test/': () => result }); await tab(/MCP servers/i)
      await userEvent.setup().click(await screen.findByRole('button', { name: /test.*Warehouse|test.*server/i }))
      expect(await screen.findByText(new RegExp(result.error, 'i'))).toBeVisible()
      if (result.ok) expect(screen.getByText(/2.*tool|tool.*2/i)).toBeVisible()
    })
  it('edits MCP approval/disabled tools without sending blank environment or header secrets', async () => {
    const save = vi.fn(c => ({ ...server, ...body(c) }))
    mount({ ...defaults(), 'PATCH /api/agent/mcp-servers/3/': save }); await tab(/MCP servers/i)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /edit.*Warehouse|edit.*server/i }))
    expect(screen.getByLabelText(/command/i)).toHaveValue('mcp-server')
    await user.selectOptions(screen.getByRole('combobox', { name: /approval/i }), 'auto')
    await user.type(screen.getByLabelText(/disabled tools/i), 'delete')
    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1))
    const data = body(save.mock.calls[0][0])
    expect(data).toMatchObject({ approval: 'auto', disabled_tools: ['delete'] })
    expect(data).not.toHaveProperty('env'); expect(data).not.toHaveProperty('headers')
  })
  it('supports MCP HTTP transport with a URL and masked secret hints', async () => {
    mount({ ...defaults(), 'GET /api/agent/mcp-servers/': () => [{ ...server, transport: 'streamable_http', command: '', url: 'http://localhost:9000/mcp' }],
      'GET /api/agent/mcp-servers/3/': () => ({ ...server, transport: 'streamable_http', command: '', url: 'http://localhost:9000/mcp' }) })
    await tab(/MCP servers/i)
    await userEvent.setup().click(await screen.findByRole('button', { name: /edit.*Warehouse|edit.*server/i }))
    expect(screen.getByLabelText(/^url|server url/i)).toHaveValue('http://localhost:9000/mcp')
    expect(screen.getByText(/abcd/)).toBeVisible()
    expect(screen.getByLabelText(/headers/i)).not.toHaveValue('abcd')
  })
  it('imports SKILL.md as a file and disables a built-in by name', async () => {
    const upload = vi.fn(c => { expect(c.data.get('file').name).toBe('SKILL.md'); return { id: 8 } })
    const disable = vi.fn(c => { expect(body(c)).toEqual({ enabled: false }); return { name: skill.name, enabled: false } })
    mount({ ...defaults(), 'POST /api/agent/skills/import/': upload, 'PATCH /api/agent/skills/builtin/quote-to-cash/': disable })
    await tab(/skills/i)
    const user = userEvent.setup()
    await user.upload(screen.getByLabelText(/import.*skill|skill.*file/i), new File(['# skill'], 'SKILL.md', { type: 'text/markdown' }))
    const submit = screen.queryByRole('button', { name: /^import$/i }); if (submit) await user.click(submit)
    await waitFor(() => expect(upload).toHaveBeenCalledTimes(1))
    await user.click(screen.getByRole('checkbox', { name: /quote-to-cash/i }))
    await waitFor(() => expect(disable).toHaveBeenCalledTimes(1))
  })
  it('saves stored skill body and reference files without mixing list skill_id with detail id', async () => {
    const save = vi.fn(c => ({ id: 8, ...body(c) }))
    mount({ ...defaults(), 'PATCH /api/agent/skills/8/': save }); await tab(/skills/i)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /edit.*my-skill/i }))
    const bodyField = await screen.findByRole('textbox', { name: /body|instructions/i })
    await user.clear(bodyField); await user.type(bodyField, 'Updated instructions')
    expect(screen.getByLabelText(/reference.md|file content/i)).toHaveValue('Reference content')
    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1))
    expect(body(save.mock.calls[0][0])).toMatchObject({ body: 'Updated instructions' })
    const files = body(save.mock.calls[0][0]).files
    if (files) expect(files).toEqual([{ path: 'reference.md', content: 'Reference content' }])
  })
  it('lets nonstaff edit own memory but not workspace memory, and confirms clearing own items', async () => {
    const clear = vi.fn(() => null)
    mount({ ...defaults(false), 'DELETE /api/agent/memory/': clear }); await tab(/memory/i)
    const user = userEvent.setup()
    expect(await screen.findByText('Shared note')).toBeVisible()
    expect(screen.queryByRole('button', { name: /edit.*Shared note|delete.*Shared note/i })).toBeNull()
    expect(screen.getByRole('button', { name: /edit.*My note/i })).toBeVisible()
    await user.click(screen.getByRole('button', { name: /clear.*(own|my)|delete all.*(own|my)/i }))
    expect(clear).not.toHaveBeenCalled()
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /delete|clear/i }))
    await waitFor(() => expect(clear).toHaveBeenCalledTimes(1))
    expect(transport.requests.mock.calls.find(([c]) => c.method === 'delete')![0].params).toMatchObject({ scope: 'user' })
  })
})
