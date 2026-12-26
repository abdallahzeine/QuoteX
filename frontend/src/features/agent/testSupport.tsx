// Test-only wire fixtures, copied from agent/api serializers and payloads.
import { act, render } from '@testing-library/react'
import { AxiosError, AxiosHeaders } from 'axios'
import type { InternalAxiosRequestConfig } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import type { ReactNode } from 'react'
import { expect, vi } from 'vitest'
import { api } from '../../api/client'
import { SessionContext } from '../../auth/session'
import { ToastProvider } from '../../components/ui/ToastProvider'

export const stamp = '2026-11-11T10:00:00Z'
export const usage = { input_tokens: 120, output_tokens: 20, cache_read_tokens: 40, cache_write_tokens: 0 }
export const connection = { id: 1, name: 'Local model', provider: 'openai_compatible',
  base_url: 'http://localhost:1234/v1', default_model: 'local-model', params: {}, enabled: true,
  is_default: true, models_cache: [{ id: 'local-model', label: '', context_window: null, thinking: ['off', 'low', 'high'] }],
  has_api_key: true, api_key_hint: '…abcd', last_check_ok: null, last_check_message: '',
  last_check_model: '', last_check_supports_tools: null, last_checked_at: null }
export const providers = { can_manage: false, kinds: ['openai_compatible'], kind_labels: { openai_compatible: 'OpenAI-compatible' },
  default_base_url: 'https://openrouter.ai/api/v1',
  fields: ['name', 'provider', 'base_url', 'api_key', 'default_model', 'params'],
  presets: [{ name: 'Ollama', kind: 'openai_compatible', base_url: 'http://localhost:11434/v1',
    needs_api_key: false }] }
export const conversation = { id: 7, title: 'Quote review', connection: 1, model: 'local-model',
  permission_mode: 'auto', thinking: '', use_memory: true, archived: false, created_at: stamp, updated_at: stamp }
export const call = { id: 91, run_id: 12, message_seq: 2, tool_use_id: 'provider-id', name: 'quote_delete',
  source: 'erp', risk: 'destructive', arguments: { quote_id: 9 }, status: 'pending_approval',
  result_summary: '', result: null, refs: [], error: '', decided_by: '', decision_reason: '',
  created_at: stamp, started_at: null, finished_at: null }
export const run = { id: 12, conversation_id: 7, status: 'awaiting_approval', steps: 1, usage,
  error: '', cancel_requested: false, tainted: true, created_at: stamp, started_at: stamp,
  finished_at: null, pending_approvals: [call] }
export const message = (seq: number, text: string, role = 'assistant') => ({ id: seq, seq, role,
  content: [{ type: 'text', text }], usage: role === 'assistant' ? usage : {}, created_at: stamp, tool_calls: [] })
export const event = (seq: number, type: string, payload: Record<string, unknown> = {}) =>
  ({ seq, type, payload: { v: 1, ...payload }, created_at: stamp })
export const eventPage = (events: ReturnType<typeof event>[] = [], status = 'running', has_more = false, after = 0) =>
  ({ events, status, next_seq: events.at(-1)?.seq ?? after, has_more })
export const page = <T,>(results: T[]) => ({ count: results.length, page: 1, num_pages: 1,
  page_size: 50, has_next: false, has_previous: false, results })
export const settings = { default_permission_mode: 'auto', custom_instructions: '', search_backend: 'duckduckgo',
  search_base_url: '', has_search_key: true, search_key_hint: '…abcd', memory_write_mode: 'auto',
  disabled_builtin_skills: [], limits: {} }
export const server = { id: 3, name: 'Warehouse', slug: 'warehouse', transport: 'stdio', command: 'mcp-server',
  args: [], url: '', approval: 'ask', disabled_tools: [], timeout_s: 30, enabled: true, status: 'ok',
  last_error: '', tools_cache: [], tools_fetched_at: stamp, has_env: true, env_hint: { TOKEN: '…abcd' },
  has_headers: true, headers_hint: { Authorization: '…abcd' } }
export const skill = { name: 'quote-to-cash', description: 'Quote workflow', source: 'builtin', enabled: true,
  files: [], skill_id: null, overrides_builtin: false }
export const memory = { id: 4, scope: 'user', kind: 'preference', title: 'My note', content: 'Use concise replies',
  pinned: false, enabled: true, source: 'user', source_conversation: null, use_count: 0,
  last_used_at: null, created_at: stamp, updated_at: stamp }

export function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
export async function flush() { await act(async () => { for (let i = 0; i < 12; i++) await Promise.resolve() }) }
export const body = (config: InternalAxiosRequestConfig) =>
  typeof config.data === 'string' ? JSON.parse(config.data) : config.data
export const urlOf = (config: InternalAxiosRequestConfig) => {
  const url = new URL(api.getUri(config), 'http://localhost')
  return { path: url.pathname, query: url.searchParams }
}
export function httpError(config: InternalAxiosRequestConfig, data = { detail: 'Try again' }, status = 503) {
  return new AxiosError('Request failed', 'ERR_BAD_RESPONSE', config, undefined,
    { data, status, statusText: 'Error', headers: new AxiosHeaders(), config })
}
type Handler = (config: InternalAxiosRequestConfig) => unknown | Promise<unknown>
export function wire(handlers: Record<string, Handler>) {
  const original = api.defaults.adapter
  const unexpected: string[] = []
  const requests = vi.fn(async (config: InternalAxiosRequestConfig) => {
    const key = `${config.method?.toUpperCase()} ${urlOf(config).path}`
    if (!handlers[key]) { unexpected.push(key); throw new Error(`Unexpected agent request: ${key}`) }
    const data = await handlers[key](config)
    return { data, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config }
  })
  api.defaults.adapter = requests
  return { requests, restore: () => { api.defaults.adapter = original; expect(unexpected, 'Unexpected agent HTTP requests').toEqual([]) } }
}
export function chatHandlers(latest: unknown = null) {
  return {
    'GET /api/agent/providers/': () => providers,
    'GET /api/agent/connections/': () => [connection],
    'POST /api/agent/connections/1/models/refresh/': () => connection.models_cache,
    'GET /api/agent/settings/': () => settings,
    'GET /api/agent/conversations/': () => page([conversation]),
    'GET /api/agent/conversations/7/': () => ({ ...conversation, latest_run: latest }),
    'GET /api/agent/conversations/7/messages/': () => ({ results: [], has_more: false, next_seq: 0 }),
    'GET /api/agent/runs/12/': () => latest,
    'GET /api/agent/runs/12/events/': () => eventPage([], run.status),
  }
}
export function renderPage(node: ReactNode, path = '/agent/c/7/') {
  return render(<SessionContext.Provider value={{ user: { id: 1, username: 'owner' },
    status: 'authenticated', login: vi.fn(), logout: vi.fn() }}>
    <ToastProvider><MemoryRouter initialEntries={[path]}><Routes>
      <Route path="/agent/" element={node} /><Route path="/agent/c/:id/" element={node} />
      <Route path="/agent/settings/" element={node} />
    </Routes></MemoryRouter></ToastProvider></SessionContext.Provider>)
}
