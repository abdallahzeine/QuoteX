import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { changePassword, createRecoveryCode, fetchRecoveryCodeStatus, resetPassword } from '../api/auth'
import { ToastProvider } from '../components/ui/ToastProvider'
import AccountPage from '../pages/AccountPage'
import ForgotPasswordPage from '../pages/ForgotPasswordPage'
import LoginPage from '../pages/LoginPage'
import { SessionContext } from './session'

vi.mock('../api/auth', () => ({
  changePassword: vi.fn(),
  createRecoveryCode: vi.fn(),
  fetchRecoveryCodeStatus: vi.fn(),
  resetPassword: vi.fn(),
}))

const CODE = 'AAAAA-BBBBB-CCCCC-DDDDD-EEEEE'
const login = vi.fn()

function open(path: string) {
  render(
    <ToastProvider>
      <MemoryRouter initialEntries={[path]}>
        <SessionContext
          value={{
            user: null,
            status: 'anonymous',
            expired: false,
            retry: vi.fn(),
            login,
            setup: vi.fn(),
            logout: vi.fn(),
          }}
        >
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/settings/account/" element={<AccountPage />} />
          </Routes>
        </SessionContext>
      </MemoryRouter>
    </ToastProvider>,
  )
}

beforeEach(() => vi.clearAllMocks())
afterEach(cleanup)

describe('sign-in', () => {
  it('remembers you unless you untick the box', async () => {
    const user = userEvent.setup()
    open('/login')
    expect(screen.getByRole('checkbox', { name: 'Remember me' })).toBeChecked()
    await user.type(screen.getByLabelText(/username/i), 'owner')
    await user.type(screen.getByLabelText(/^password/i), 'secret-pass-1')
    await user.click(screen.getByRole('button', { name: 'Sign In' }))
    expect(login).toHaveBeenCalledWith({
      username: 'owner',
      password: 'secret-pass-1',
      remember_me: true,
    })
  })

  it('resets a forgotten password with the code and shows the next one', async () => {
    vi.mocked(resetPassword)
      .mockRejectedValueOnce({
        isAxiosError: true,
        response: { status: 400, data: { detail: 'The username or recovery code is not right.' } },
      })
      .mockResolvedValueOnce({ data: { recovery_code: CODE } } as never)
    const user = userEvent.setup()
    open('/login')
    await user.click(screen.getByRole('link', { name: 'Forgot password?' }))

    await user.type(screen.getByLabelText(/username/i), 'owner')
    await user.type(screen.getByLabelText(/recovery code/i), 'old-code')
    await user.type(screen.getByLabelText(/^new password \*/i), 'Silver-cloud-77')
    await user.type(screen.getByLabelText(/new password again/i), 'Silver-cloud-77')
    await user.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('is not right')

    await user.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(await screen.findByLabelText('Recovery code')).toHaveTextContent(CODE)
    await user.click(screen.getByRole('button', { name: 'Continue to sign in' }))
    expect(screen.getByRole('button', { name: 'Sign In' })).toBeInTheDocument()
  })
})

describe('the account page', () => {
  it('reminds an account without a code, and creates one after the password', async () => {
    vi.mocked(fetchRecoveryCodeStatus).mockResolvedValue({ data: { exists: false } } as never)
    vi.mocked(createRecoveryCode).mockResolvedValue({ data: { recovery_code: CODE } } as never)
    const user = userEvent.setup()
    open('/settings/account/')

    expect(await screen.findByText(/you have no recovery code yet/i)).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await user.type(screen.getByLabelText(/current password/i, { selector: '#recovery-password' }), 'pw')
    await user.click(screen.getByRole('button', { name: 'Create recovery code' }))
    expect(createRecoveryCode).toHaveBeenCalledWith('pw')
    expect(await screen.findByLabelText('Recovery code')).toHaveTextContent(CODE)
    await user.click(screen.getByRole('button', { name: 'Copy' }))
    expect(screen.getByRole('button', { name: 'Copied' })).toBeInTheDocument()
    expect(await navigator.clipboard.readText()).toBe(CODE)

    await user.click(screen.getByRole('button', { name: 'I have written it down' }))
    expect(screen.queryByText(CODE)).not.toBeInTheDocument()
    expect(screen.queryByText(/you have no recovery code yet/i)).not.toBeInTheDocument()
  })

  it('changes the password', async () => {
    vi.mocked(fetchRecoveryCodeStatus).mockResolvedValue({ data: { exists: true } } as never)
    vi.mocked(changePassword).mockResolvedValue({} as never)
    const user = userEvent.setup()
    open('/settings/account/')
    expect(screen.queryByText(/you have no recovery code yet/i)).not.toBeInTheDocument()

    await user.type(screen.getByLabelText(/current password/i, { selector: '#current_password' }), 'a')
    await user.type(screen.getByLabelText(/^new password \*/i), 'b')
    await user.type(screen.getByLabelText(/new password again/i), 'b')
    await user.click(screen.getByRole('button', { name: 'Change password' }))

    expect(changePassword).toHaveBeenCalledWith({
      current_password: 'a',
      password: 'b',
      password_confirm: 'b',
    })
    expect(await screen.findByText(/password changed/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/new password again/i)).toHaveValue('')
  })
})
