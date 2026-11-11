import { cleanup, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import AgentChatPage from './pages/AgentChatPage'
import { chatHandlers, renderPage, run, wire } from './testSupport'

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
