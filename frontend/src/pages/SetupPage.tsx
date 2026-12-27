import { useState, type FormEvent } from 'react'
import { isAxiosError } from 'axios'
import { Link, Navigate } from 'react-router-dom'
import { useSession } from '../auth/session'
import { Unreachable } from '../auth/Unreachable'
import { btnPrimary, inputClass } from '../components/ui/classes'
import { apiFieldErrors, type FieldErrors } from '../shared/apiError'

export default function SetupPage() {
  const { status, retry, setup } = useSession()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [passwordConfirm, setPasswordConfirm] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  const [alreadyExists, setAlreadyExists] = useState(false)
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

  if (status === 'authenticated') {
    return <Navigate to="/" replace />
  }

  if (status === 'anonymous') {
    return <Navigate to="/login" replace />
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setErrors({})
    setAlreadyExists(false)

    const local: FieldErrors = {}
    if (!username.trim()) local.username = ['Please enter a username.']
    if (!password) local.password = ['Please enter a password.']
    if (!passwordConfirm) {
      local.password_confirm = ['Please enter your password a second time.']
    } else if (password && password !== passwordConfirm) {
      local.password_confirm = ['Passwords do not match.']
    }
    if (Object.keys(local).length > 0) {
      setErrors(local)
      return
    }

    setSubmitting(true)
    try {
      await setup({
        username: username.trim(),
        password,
        password_confirm: passwordConfirm,
      })
    } catch (err) {
      if (isAxiosError(err) && err.response?.status === 403) {
        setAlreadyExists(true)
      }
      setErrors(apiFieldErrors(err, 'Could not create the account. Try again.'))
    } finally {
      setSubmitting(false)
    }
  }

  const generalErrors = errors.__all__ ?? []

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
          <h2 className="mt-6 text-xl font-semibold text-quotex-text">Create your account</h2>
          <p className="mt-1 text-sm text-quotex-text-muted">
            Set up your QuoteX account to get started.
          </p>
        </div>

        <div className="card bg-quotex-surface border border-quotex-border shadow-xl">
          <div className="card-body">
            {generalErrors.length > 0 ? (
              <div
                role="alert"
                className="rounded-lg border border-quotex-error/40 bg-quotex-error/10 p-3 text-sm text-quotex-error space-y-1"
              >
                {generalErrors.map((msg) => (
                  <p key={msg}>{msg}</p>
                ))}
                {alreadyExists ? (
                  <p className="pt-1">
                    <Link to="/login" className="underline font-medium">
                      Go to Sign In
                    </Link>
                  </p>
                ) : null}
              </div>
            ) : null}

            <form onSubmit={onSubmit} noValidate className="space-y-5">
              <div className="form-control w-full">
                <label className="label" htmlFor="setup-username">
                  <span className="label-text text-quotex-text font-medium">
                    Username <span className="text-error">*</span>
                  </span>
                </label>
                <input
                  id="setup-username"
                  type="text"
                  name="username"
                  required
                  autoFocus
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className={inputClass}
                  placeholder="Choose a username"
                  autoComplete="username"
                  aria-invalid={Boolean(errors.username?.length)}
                />
                {errors.username?.map((msg) => (
                  <p key={msg} role="alert" className="mt-1 text-sm text-quotex-error">
                    {msg}
                  </p>
                ))}
              </div>

              <div className="form-control w-full">
                <label className="label" htmlFor="setup-password">
                  <span className="label-text text-quotex-text font-medium">
                    Password <span className="text-error">*</span>
                  </span>
                </label>
                <input
                  id="setup-password"
                  type="password"
                  name="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={inputClass}
                  placeholder="At least 8 characters"
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.password?.length)}
                />
                {errors.password?.map((msg) => (
                  <p key={msg} role="alert" className="mt-1 text-sm text-quotex-error">
                    {msg}
                  </p>
                ))}
              </div>

              <div className="form-control w-full">
                <label className="label" htmlFor="setup-password-confirm">
                  <span className="label-text text-quotex-text font-medium">
                    Confirm password <span className="text-error">*</span>
                  </span>
                </label>
                <input
                  id="setup-password-confirm"
                  type="password"
                  name="password_confirm"
                  required
                  value={passwordConfirm}
                  onChange={(e) => setPasswordConfirm(e.target.value)}
                  className={inputClass}
                  placeholder="Re-enter your password"
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.password_confirm?.length)}
                />
                {errors.password_confirm?.map((msg) => (
                  <p key={msg} role="alert" className="mt-1 text-sm text-quotex-error">
                    {msg}
                  </p>
                ))}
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
                  'Create Account'
                )}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}
