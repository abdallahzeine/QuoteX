import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from './api/client'
import { RequireAuth, SessionProvider } from './auth/SessionProvider'
import { ConfirmDialog } from './components/ui/ConfirmDialog'
import { ToastProvider } from './components/ui/ToastProvider'
import AppLayout from './components/layout/AppLayout'
import { downloadPdf } from './features/pdf/components/pdfOutput'
import { useLeaveGuard } from './features/pdf/editor/useLeaveGuard'
import LoginPage from './pages/LoginPage'
import SetupPage from './pages/SetupPage'
import { DESKTOP_CLOSE_REQUESTED_EVENT } from './shared/desktop'

type Reply = [status: number, data: unknown] | 'unreachable'

const realAdapter = api.defaults.adapter

function serve(handle: (request: InternalAxiosRequestConfig) => Reply) {
  api.defaults.adapter = async (config) => {
    const reply = handle(config)
    if (reply === 'unreachable') throw new AxiosError('Network Error', 'ERR_NETWORK', config)
    const [status, data] = reply
    const response = { data, status, statusText: '', headers: {}, config }
    if (status < 400) return response
    throw new AxiosError('Request failed', 'ERR_BAD_RESPONSE', config, null, response)
  }
}

beforeEach(() => {
  delete window.__TAURI_INTERNALS__
})

afterEach(() => {
  cleanup()
  delete window.__TAURI_INTERNALS__
  api.defaults.adapter = realAdapter
})

describe('first-start account setup', () => {
  function openFirstRun(path = '/') {
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <SessionProvider>
            <Routes>
              <Route path="/setup" element={<SetupPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route element={<RequireAuth />}>
                <Route path="*" element={<h1>App Ready</h1>} />
              </Route>
            </Routes>
          </SessionProvider>
        </MemoryRouter>
      </ToastProvider>,
    )
  }

  it('redirects to Create your account when no user exists and signs in after creation', async () => {
    serve(({ url, method }) => {
      if (url === '/api/auth/me/') {
        return [403, { detail: 'No credentials.', code: 'not_authenticated' }]
      }
      if (url === '/api/auth/setup/' && method === 'get') {
        return [200, { needs_setup: true }]
      }
      if (url === '/api/auth/setup/' && method === 'post') {
        return [201, { id: 1, username: 'owner', recovery_code: 'AAAAA-BBBBB-CCCCC-DDDDD-EEEEE' }]
      }
      return [404, {}]
    })

    const user = userEvent.setup()
    openFirstRun('/')

    expect(
      await screen.findByRole('heading', { name: 'Create your account' }),
    ).toBeInTheDocument()

    // Mismatched passwords show plain-word error without posting
    await user.type(screen.getByLabelText(/username/i), 'owner')
    await user.type(screen.getByLabelText(/^password/i), 'StrongPass!123')
    await user.type(screen.getByLabelText(/confirm password/i), 'Different!123')
    await user.click(screen.getByRole('button', { name: 'Create Account' }))
    expect(await screen.findByText('Passwords do not match.')).toBeInTheDocument()

    // Matching passwords create the account and enter the app
    await user.clear(screen.getByLabelText(/confirm password/i))
    await user.type(screen.getByLabelText(/confirm password/i), 'StrongPass!123')
    await user.click(screen.getByRole('button', { name: 'Create Account' }))

    // The code is read before the app opens, with what losing it means.
    expect(await screen.findByLabelText('Recovery code')).toHaveTextContent(
      'AAAAA-BBBBB-CCCCC-DDDDD-EEEEE',
    )
    expect(screen.getByText(/without the password and this code there is no way in/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Copy' }))
    expect(await navigator.clipboard.readText()).toBe('AAAAA-BBBBB-CCCCC-DDDDD-EEEEE')
    await user.click(screen.getByRole('button', { name: 'I have written it down' }))
    expect(await screen.findByRole('heading', { name: 'App Ready' })).toBeInTheDocument()
  })

  it('shows Django password validator errors in plain words', async () => {
    serve(({ url, method }) => {
      if (url === '/api/auth/me/') return [403, { code: 'not_authenticated' }]
      if (url === '/api/auth/setup/' && method === 'get') return [200, { needs_setup: true }]
      if (url === '/api/auth/setup/' && method === 'post') {
        return [400, { password: ['This password is too short. It must contain at least 8 characters.'] }]
      }
      return [404, {}]
    })

    const user = userEvent.setup()
    openFirstRun('/login')

    expect(
      await screen.findByRole('heading', { name: 'Create your account' }),
    ).toBeInTheDocument()
    await user.type(screen.getByLabelText(/username/i), 'owner')
    await user.type(screen.getByLabelText(/^password/i), 'short')
    await user.type(screen.getByLabelText(/confirm password/i), 'short')
    await user.click(screen.getByRole('button', { name: 'Create Account' }))

    expect(
      await screen.findByText(/This password is too short/i),
    ).toBeInTheDocument()
  })
})

describe('app version', () => {
  function openApp() {
    serve(() => [200, { id: 1, username: 'owner' }])
    render(
      <ToastProvider>
        <MemoryRouter>
          <SessionProvider>
            <AppLayout />
          </SessionProvider>
        </MemoryRouter>
      </ToastProvider>,
    )
  }

  it('shows the version the desktop shell reports', async () => {
    const invoke = vi.fn(async () => '1.2.3')
    window.__TAURI_INTERNALS__ = { invoke: invoke as never }

    openApp()

    expect(await screen.findByText('Version 1.2.3')).toBeInTheDocument()
    expect(invoke).toHaveBeenCalledWith('plugin:app|version', undefined)
  })

  it('shows no version in a browser', () => {
    openApp()

    expect(screen.queryByText(/^Version/)).not.toBeInTheDocument()
  })
})

describe('desktop shell bridge', () => {
  it('saves PDFs via Tauri command when inside the desktop shell', async () => {
    const file = { id: 0, path: 'D:\\Offers\\Quotation-Q-1-شركة.pdf' }
    const invoke = vi.fn(async () => file)
    window.__TAURI_INTERNALS__ = { invoke: invoke as never }

    const bytes = new Uint8Array([37, 80, 68, 70])
    const saved = await downloadPdf(bytes, 'Quotation-Q-1-شركة.pdf')

    expect(saved).toEqual(file)
    expect(invoke).toHaveBeenCalledWith('save_pdf', {
      fileName: 'Quotation-Q-1-شركة.pdf',
      base64Data: 'JVBERg==',
    })
  })

  it('syncs dirty state to desktop shell and asks before closing window', async () => {
    const invoke = vi.fn(async () => undefined)
    window.__TAURI_INTERNALS__ = { invoke: invoke as never }

    function DirtyForm() {
      const guard = useLeaveGuard(true)
      return guard.asking ? (
        <ConfirmDialog
          open
          title="Discard unsaved changes?"
          confirmLabel="Discard changes"
          cancelLabel="Keep editing"
          onConfirm={guard.leave}
          onCancel={guard.stay}
        >
          Unsaved changes
        </ConfirmDialog>
      ) : (
        <div>Editing</div>
      )
    }

    const user = userEvent.setup()
    const { unmount } = render(
      <MemoryRouter>
        <DirtyForm />
      </MemoryRouter>,
    )

    await waitFor(() =>
      expect(invoke).toHaveBeenCalledWith('set_unsaved_changes', { dirty: true }),
    )

    // Simulate the Rust shell forwarding a window close request
    act(() => {
      window.dispatchEvent(new CustomEvent(DESKTOP_CLOSE_REQUESTED_EVENT))
    })

    expect(await screen.findByText('Discard unsaved changes?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Discard changes' }))

    await waitFor(() => expect(invoke).toHaveBeenCalledWith('confirm_close_window', undefined))

    unmount()
    await waitFor(() =>
      expect(invoke).toHaveBeenCalledWith('set_unsaved_changes', { dirty: false }),
    )
  })
})
