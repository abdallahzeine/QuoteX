import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { resetPassword } from '../api/auth'
import { AuthScreen } from '../auth/AuthScreen'
import { RecoveryCodeNotice } from '../auth/RecoveryCodeNotice'
import { useSession } from '../auth/session'
import { btnPrimary, inputClass } from '../components/ui/classes'
import { FormErrors } from '../components/ui/FormErrors'
import { FormField } from '../components/ui/FormField'
import { apiFieldErrors, type FieldErrors } from '../shared/apiError'

const FIELDS = [
  { name: 'username', label: 'Username', type: 'text', autoComplete: 'username' },
  { name: 'recovery_code', label: 'Recovery code', type: 'text', autoComplete: 'off' },
  { name: 'password', label: 'New password', type: 'password', autoComplete: 'new-password' },
  {
    name: 'password_confirm',
    label: 'New password again',
    type: 'password',
    autoComplete: 'new-password',
  },
] as const

const EMPTY = { username: '', recovery_code: '', password: '', password_confirm: '' }
const LABELS = Object.fromEntries(FIELDS.map((field) => [field.name, field.label]))

export default function ForgotPasswordPage() {
  const { status } = useSession()
  const navigate = useNavigate()
  const [values, setValues] = useState(EMPTY)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [nextCode, setNextCode] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated') return <Navigate to="/" replace />
  if (status === 'setup') return <Navigate to="/setup" replace />

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setErrors({})
    setSubmitting(true)
    try {
      const res = await resetPassword(values)
      setValues(EMPTY)
      setNextCode(res.data.recovery_code)
    } catch (err) {
      setErrors(apiFieldErrors(err, 'Could not reset the password. Try again.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthScreen
      title={nextCode ? 'Your password was changed' : 'Forgot password'}
      intro={
        nextCode
          ? 'The code you used no longer works. This is your new one.'
          : 'Set a new password with your recovery code.'
      }
    >
      <div className="card bg-quotex-surface border border-quotex-border shadow-xl">
        <div className="card-body">
          {nextCode ? (
            <RecoveryCodeNotice
              code={nextCode}
              doneLabel="Continue to sign in"
              onDone={() => navigate('/login', { replace: true })}
            />
          ) : (
            <form onSubmit={onSubmit} noValidate className="space-y-5">
              <FormErrors errors={errors} fields={LABELS} />
              {FIELDS.map((field, index) => (
                <FormField
                  key={field.name}
                  label={field.label}
                  htmlFor={field.name}
                  required
                  error={errors[field.name]?.join(' ')}
                >
                  <input
                    id={field.name}
                    name={field.name}
                    type={field.type}
                    autoComplete={field.autoComplete}
                    autoFocus={index === 0}
                    spellCheck={false}
                    required
                    value={values[field.name]}
                    onChange={(e) => setValues({ ...values, [field.name]: e.target.value })}
                    className={inputClass}
                  />
                </FormField>
              ))}
              <button
                type="submit"
                disabled={submitting}
                aria-busy={submitting}
                className={`${btnPrimary} w-full`}
              >
                {submitting ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  'Set new password'
                )}
              </button>
              <p className="text-center">
                <Link to="/login" className="link link-primary text-sm">
                  Back to sign in
                </Link>
              </p>
            </form>
          )}
        </div>
      </div>
    </AuthScreen>
  )
}
