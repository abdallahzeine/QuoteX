import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { SessionContext } from './auth/session'
import { ToastProvider } from './components/ui/ToastProvider'

vi.mock('./pages/QuotesPage', () => ({ default: () => <h1>Quotes list</h1> }))

afterEach(cleanup)

function open(path: string) {
  const session = {
    user: null,
    status: 'authenticated' as const,
    expired: false,
    retry: vi.fn(),
    login: vi.fn(),
    setup: vi.fn(),
    logout: vi.fn(),
  }
  render(
    <ToastProvider>
      <SessionContext value={session}>
        <MemoryRouter initialEntries={[path]}>
          <App />
        </MemoryRouter>
      </SessionContext>
    </ToastProvider>,
  )
}

describe('the start page', () => {
  it('is the quotes list at /', async () => {
    open('/')
    expect(await screen.findByRole('heading', { name: 'Quotes list' })).toBeInTheDocument()
  })

  it('is the quotes list after signing in', async () => {
    open('/login')
    expect(await screen.findByRole('heading', { name: 'Quotes list' })).toBeInTheDocument()
  })
})
