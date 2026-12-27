import { useState, type FormEvent } from 'react'
import { isAxiosError } from 'axios'
import { Navigate, useLocation, type Location } from 'react-router-dom'
import { useSession } from '../auth/session'
import { Unreachable } from '../auth/Unreachable'
import { btnPrimary, inputClass } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'

function loginErrorMessage(err: unknown) {
  const status = isAxiosError(err) ? err.response?.status : undefined
  const fallback =
    status === 400 || status === 401 || status === 403
      ? 'Invalid username or password.'
      : 'Unable to sign in. Check your connection and try again.'
  return apiErrorMessage(err, fallback)
}

export default function LoginPage() {
  const { status, expired, retry, login } = useSession()
  const toast = useToast()
  const location = useLocation()
  // The whole location, so list filters and page numbers come back too.
  const from = (location.state as { from?: Location } | null)?.from ?? '/'
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [rememberMe, setRememberMe] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'loading') {
    return (
      <div
        className="min-h-screen flex items-center justify-center bg-quotex-bg"
        role="status"
        aria-label="Loading"
      >
        <span className="loading loading-spinner loading-lg text-primary" aria-hidden />
      </div>
    )
  }

  if (status === 'error') return <Unreachable onRetry={retry} />

  if (status === 'setup') {
    return <Navigate to="/setup" replace />
  }

  if (status === 'authenticated') {
    return <Navigate to={from} replace />
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    try {
      await login({ username, password, remember_me: rememberMe })
    } catch (err) {
      toast.error(loginErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="min-h-screen flex items-center justify-center py-12 px-4 sm:px-6 lg:px-8 text-quotex-text"
      style={{ background: 'linear-gradient(135deg, #f4f1ee 0%, #a63b3a 100%)' }}
    >
      <div className="max-w-md w-full space-y-8">
        <div className="text-center">
          <div className="flex justify-center mb-4">
            <img src="/logo/QuoteX.svg" alt="QuoteX Logo" className="h-16" />
          </div>
          <p className="text-quotex-text-muted">Quotes &amp; Delivery Notes</p>
          <h2 className="mt-6 text-xl font-semibold text-quotex-text">Sign in to your account</h2>
        </div>

        {expired ? (
          <p
            role="status"
            className="rounded-lg border border-quotex-border bg-quotex-surface p-3 text-center text-sm text-quotex-text"
          >
            Your session has ended. Sign in again to return to where you were.
          </p>
        ) : null}

        <div className="card bg-quotex-surface border border-quotex-border shadow-xl">
          <div className="card-body">
            <form onSubmit={onSubmit} className="space-y-6">
              <div className="form-control w-full">
                <label className="label" htmlFor="username">
                  <span className="label-text text-quotex-text font-medium">
                    Username <span className="text-error">*</span>
                  </span>
                </label>
                <input
                  id="username"
                  type="text"
                  name="username"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className={inputClass}
                  placeholder="Enter your username"
                  autoComplete="username"
                />
              </div>

              <div className="form-control w-full">
                <label className="label" htmlFor="password">
                  <span className="label-text text-quotex-text font-medium">
                    Password <span className="text-error">*</span>
                  </span>
                </label>
                <input
                  id="password"
                  type="password"
                  name="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={inputClass}
                  placeholder="Enter your password"
                  autoComplete="current-password"
                />
              </div>

              <div className="flex items-center">
                <input
                  id="remember_me"
                  type="checkbox"
                  name="remember_me"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="checkbox checkbox-primary checkbox-sm"
                />
                <label htmlFor="remember_me" className="label cursor-pointer">
                  <span className="label-text text-quotex-text-muted ml-2">Remember me</span>
                </label>
              </div>

              <button
                type="submit"
                disabled={submitting}
                aria-busy={submitting}
                className={`${btnPrimary} w-full`}
              >
                {submitting ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  'Sign In'
                )}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}
