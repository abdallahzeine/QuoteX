import { afterEach, describe, expect, it } from 'vitest'
import { agentApi } from './api'
import { api as sharedClient } from '../../api/client'
import { body, connection, eventPage, httpError, page, providers, urlOf, wire } from './testSupport'
import { parseApiError } from '../../shared/apiError'

let transport: ReturnType<typeof wire>
afterEach(() => transport?.restore())

describe('agentApi uses the existing session/CSRF Axios instance', () => {
  it.each([
    ['getConversation', [7], 'GET', 'conversations/7/'],
    ['createConversation', [{ title: 'New' }], 'POST', 'conversations/'],
    ['updateConversation', [7, { title: 'Renamed' }], 'PATCH', 'conversations/7/'],
    ['deleteConversation', [7], 'DELETE', 'conversations/7/'],
    ['getRun', [12], 'GET', 'runs/12/'],
    ['getSettings', [], 'GET', 'settings/'],
    ['listTools', [], 'GET', 'tools/'],
    ['listToolCalls', [{ run: 12 }], 'GET', 'tool-calls/'],
    ['createConnection', [{ name: 'New', provider: 'openai_compatible', base_url: 'http://localhost:1234/v1' }], 'POST', 'connections/'],
    ['deleteConnection', [1], 'DELETE', 'connections/1/'],
    ['testConnection', [1], 'POST', 'connections/1/test/'],
    ['refreshModels', [1], 'POST', 'connections/1/models/refresh/'],
    ['listMcpServers', [], 'GET', 'mcp-servers/'],
    ['createMcpServer', [{ name: 'New', slug: 'new', transport: 'stdio', command: 'mcp-server' }], 'POST', 'mcp-servers/'],
    ['deleteMcpServer', [3], 'DELETE', 'mcp-servers/3/'],
    ['testMcpServer', [3], 'POST', 'mcp-servers/3/test/'],
    ['listSkills', [], 'GET', 'skills/'],
    ['getSkill', [8], 'GET', 'skills/8/'],
    ['createSkill', [{ name: 'new', description: 'New skill', body: '' }], 'POST', 'skills/'],
    ['updateSkill', [8, { enabled: false }], 'PATCH', 'skills/8/'],
    ['deleteSkill', [8], 'DELETE', 'skills/8/'],
    ['listMemory', [{ scope: 'user' }], 'GET', 'memory/'],
    ['createMemory', [{ scope: 'user', kind: 'fact', title: 'Note', content: 'Text' }], 'POST', 'memory/'],
    ['updateMemory', [4, { pinned: true }], 'PATCH', 'memory/4/'],
    ['deleteMemory', [4], 'DELETE', 'memory/4/'],
  ] as const)('%s maps to its existing endpoint', async (name, args, method, path) => {
    transport = wire({ [`${method} /api/agent/${path}`]: c => {
      const input = args.at(-1)
      if (method === 'PATCH' || method === 'POST') expect(body(c) ?? {}).toEqual(typeof input === 'object' ? input : {})
      if (method === 'GET' && typeof input === 'object') {
        for (const [key, value] of Object.entries(input)) expect(urlOf(c).query.get(key)).toBe(String(value))
      }
      return { ok: true }
    } })
    // All named wrappers below are the documented proposed public API surface.
    const fn = agentApi[name] as (...values: unknown[]) => Promise<unknown>
    expect(typeof fn).toBe('function')
    await fn(...args)
    expect(transport.requests).toHaveBeenCalledTimes(1)
  })
  it('preserves provider metadata and capability without probing a write endpoint', async () => {
    transport = wire({ 'GET /api/agent/providers/': () => providers })
    expect(await agentApi.getProviders()).toEqual(providers)
    expect(transport.requests).toHaveBeenCalledTimes(1)
    expect(sharedClient.defaults.withCredentials).toBe(true)
    expect(sharedClient.defaults.xsrfCookieName).toBe('csrftoken')
    expect(sharedClient.defaults.xsrfHeaderName).toBe('X-CSRFToken')
  })
  it('passes conversation filters and both distinct pagination contracts', async () => {
    transport = wire({
      'GET /api/agent/conversations/': c => {
        expect(Object.fromEntries(urlOf(c).query)).toEqual({ search: 'Acme & sons', archived: 'false', page: '2' })
        return page([])
      },
      'GET /api/agent/conversations/7/messages/': c => {
        expect(Object.fromEntries(urlOf(c).query)).toEqual({ after: '50', limit: '50' })
        return { results: [], has_more: false, next_seq: 50 }
      },
      'GET /api/agent/runs/12/events/': c => {
        expect(urlOf(c).query.get('after')).toBe('500')
        return eventPage([], 'completed', false, 500)
      },
    })
    await agentApi.listConversations({ search: 'Acme & sons', archived: false, page: 2 })
    await agentApi.listMessages(7, { after: 50, limit: 50 })
    await agentApi.getRunEvents(12, 500)
  })
  it('sends canonical text and a decision list, and uses POST for cancel/resume', async () => {
    transport = wire({
      'POST /api/agent/conversations/7/messages/': c => { expect(body(c)).toEqual({ text: 'Review quote' }); return { id: 12 } },
      'POST /api/agent/runs/12/approvals/': c => {
        expect(body(c)).toEqual([{ tool_call_id: 91, decision: 'deny', remember: false, reason: 'Wrong quote' }]); return { id: 12 }
      },
      'POST /api/agent/runs/12/cancel/': () => ({ id: 12 }),
      'POST /api/agent/runs/12/resume/': () => ({ id: 12 }),
    })
    await agentApi.sendMessage(7, 'Review quote')
    await agentApi.decideApprovals(12, [{ tool_call_id: 91, decision: 'deny', remember: false, reason: 'Wrong quote' }])
    await agentApi.cancelRun(12); await agentApi.resumeRun(12)
    expect(transport.requests).toHaveBeenCalledTimes(4)
  })
  it('PATCH sends only supplied writable fields, retaining omitted credentials', async () => {
    transport = wire({
      'PATCH /api/agent/connections/1/': c => { expect(body(c)).toEqual({ name: 'Renamed' }); return connection },
      'PATCH /api/agent/settings/': c => { expect(body(c)).toEqual({ memory_write_mode: 'ask' }); return {} },
      'PATCH /api/agent/mcp-servers/3/': c => { expect(body(c)).toEqual({ approval: 'auto', disabled_tools: ['delete'] }); return {} },
      'PUT /api/agent/tools/policy/': c => { expect(body(c)).toEqual([{ tool_name: 'quote_delete', rule: 'ask' }]); return [] },
    })
    await agentApi.updateConnection(1, { name: 'Renamed' })
    await agentApi.updateSettings({ memory_write_mode: 'ask' })
    await agentApi.updateMcpServer(3, { approval: 'auto', disabled_tools: ['delete'] })
    await agentApi.setToolPolicies([{ tool_name: 'quote_delete', rule: 'ask' }])
  })
  it('uploads the file multipart field and requests the export as a blob', async () => {
    const file = new File(['---\nname: example\n---'], 'SKILL.md', { type: 'text/markdown' })
    const zip = new Blob(['zip'], { type: 'application/zip' })
    transport = wire({
      'POST /api/agent/skills/import/': c => { expect(c.data).toBeInstanceOf(FormData); expect(c.data.get('file')).toBe(file); return { id: 2 } },
      'GET /api/agent/skills/2/export/': c => { expect(c.responseType).toBe('blob'); return zip },
      'PATCH /api/agent/skills/builtin/quote-to-cash/': c => { expect(body(c)).toEqual({ enabled: false }); return {} },
      'DELETE /api/agent/memory/': c => { expect(urlOf(c).query.get('scope')).toBe('user'); return null },
    })
    await agentApi.importSkill(file)
    expect(await agentApi.exportSkill(2)).toBe(zip)
    await agentApi.setBuiltinSkillEnabled('quote-to-cash', false)
    await agentApi.clearOwnMemory()
  })
  it('retains DRF errors for the shared safe error formatter', async () => {
    transport = wire({ 'GET /api/agent/connections/': c => { throw httpError(c, { detail: 'Re-enter the key' }, 502) } })
    try { await agentApi.listConnections(); expect.fail('must reject') } catch (error) {
      expect(parseApiError(error).message).toBe('Re-enter the key')
      expect(parseApiError(error).message).not.toContain('AxiosError')
    }
  })
})
