import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import AgentChatPage from './pages/AgentChatPage'
import AgentSettingsPage from './pages/AgentSettingsPage'
import ConversationList from './components/ConversationList'
import { chatHandlers, conversation, httpError, renderPage, run, wire } from './testSupport'
import { RuntimeHarness } from './chatHarness'

let transport: ReturnType<typeof wire> | undefined
afterEach(() => { cleanup(); transport?.restore(); transport = undefined; vi.restoreAllMocks() })

it('scrolls a pending approval into view when it appears', async () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  transport = wire(chatHandlers(run))
  renderPage(<AgentChatPage />)
  await screen.findByRole('button', { name: /^approve$/i })
  await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1))
  expect(scroll.mock.contexts[0]).toBe(screen.getByRole('region', { name: /approval required/i }))
})

const discovery = (): Parameters<typeof ConversationList>[0]['discovery'] => ({
  conversations: [conversation], setConversations: vi.fn(), search: '', setSearch: vi.fn(), archived: false,
  setArchived: vi.fn(), page: 1, setPage: vi.fn(), more: false,
})
const rail = (selected: number | null) => render(<MemoryRouter>
  <RuntimeHarness rail={{ conversations: [conversation], selected }}>
    <ConversationList discovery={discovery()} selected={selected} busy={false} loading={false} />
  </RuntimeHarness>
</MemoryRouter>)

it('collapses the conversation list on a selected conversation and lets the user reopen it', async () => {
  rail(7)
  const toggle = screen.getByRole('button', { name: /^conversations$/i })
  expect(toggle).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByRole('button', { name: /new conversation/i })).toBeVisible()
  await userEvent.setup().click(toggle)
  expect(toggle).toHaveAttribute('aria-expanded', 'true')
})

it('keeps the conversation list open when no conversation is selected', () => {
  rail(null)
  expect(screen.getByRole('button', { name: /^conversations$/i })).toHaveAttribute('aria-expanded', 'true')
})

it('shows only a styled retryable error when the settings request fails', async () => {
  transport = wire({ 'GET /api/agent/providers/': c => { throw httpError(c, { detail: 'Server unavailable' }) } })
  renderPage(<AgentSettingsPage />, '/agent/settings/')
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveClass('agent-error')
  expect(alert).toHaveTextContent('Server unavailable')
  expect(screen.queryByText(/loading settings/i)).toBeNull()
  expect(screen.getByRole('button', { name: /retry/i })).toBeVisible()
})

it('does not show the empty-conversation prompt when messages fail to load', async () => {
  transport = wire({ ...chatHandlers(), 'GET /api/agent/conversations/7/messages/': c => { throw httpError(c, { detail: 'History unavailable' }) } })
  renderPage(<AgentChatPage />)
  expect(await screen.findByText(/History unavailable/i)).toBeVisible()
  expect(screen.queryByText(/what would you like to work on/i)).toBeNull()
})

it('explains why the composer options are locked while a run is active', async () => {
  transport = wire(chatHandlers(run))
  renderPage(<AgentChatPage />)
  expect(await screen.findByText(/settings are locked while a run is active/i)).toBeVisible()
})

it('does not show the locked-settings hint when no run is active', async () => {
  transport = wire(chatHandlers())
  renderPage(<AgentChatPage />)
  await screen.findByRole('combobox', { name: /connection/i })
  expect(screen.queryByText(/settings are locked/i)).toBeNull()
})

it('hides the conversation pager when there is only one page', () => {
  rail(7)
  expect(screen.queryByRole('button', { name: /^(previous|next)$/i })).toBeNull()
})
