import { useEffect, useState, type FormEvent } from 'react'
import { changePassword, createRecoveryCode, fetchRecoveryCodeStatus } from '../api/auth'
import { RecoveryCodeNotice } from '../auth/RecoveryCodeNotice'
import { btnPrimary, inputClass } from '../components/ui/classes'
import { FormErrors } from '../components/ui/FormErrors'
import { FormField } from '../components/ui/FormField'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import { useToast } from '../components/ui/ToastProvider'
import { apiFieldErrors, type FieldErrors } from '../shared/apiError'

const PASSWORD_LABELS = {
  current_password: 'Current password',
  password: 'New password',
  password_confirm: 'New password again',
}
const NO_PASSWORDS = { current_password: '', password: '', password_confirm: '' }

function ChangePasswordPanel() {
  const toast = useToast()
  const [values, setValues] = useState(NO_PASSWORDS)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [saving, setSaving] = useState(false)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setErrors({})
    setSaving(true)
    try {
      await changePassword(values)
      setValues(NO_PASSWORDS)
      toast.success('Password changed. Any other sign-in has ended.')
    } catch (err) {
      setErrors(apiFieldErrors(err, 'Could not change the password. Try again.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Panel
      header={<h2 className="text-lg font-semibold text-quotex-text">Change password</h2>}
      bodyClassName="p-6"
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4 max-w-md">
        <FormErrors errors={errors} fields={PASSWORD_LABELS} />
        {(Object.keys(PASSWORD_LABELS) as (keyof typeof PASSWORD_LABELS)[]).map((name) => (
          <FormField
            key={name}
            label={PASSWORD_LABELS[name]}
            htmlFor={name}
            required
            error={errors[name]?.join(' ')}
          >
            <input
              id={name}
              type="password"
              required
              autoComplete={name === 'current_password' ? 'current-password' : 'new-password'}
              value={values[name]}
              onChange={(e) => setValues({ ...values, [name]: e.target.value })}
              className={inputClass}
            />
          </FormField>
        ))}
        <button type="submit" disabled={saving} aria-busy={saving} className={btnPrimary}>
          Change password
        </button>
      </form>
    </Panel>
  )
}

function RecoveryCodePanel() {
  /** `null` until the server has answered. */
  const [exists, setExists] = useState<boolean | null>(null)
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  const [code, setCode] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let cancelled = false
    fetchRecoveryCodeStatus()
      .then((res) => {
        if (!cancelled) setExists(res.data.exists)
      })
      // Only the reminder depends on it.
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setErrors({})
    setSaving(true)
    try {
      const res = await createRecoveryCode(password)
      setPassword('')
      setCode(res.data.recovery_code)
      setExists(true)
    } catch (err) {
      setErrors(apiFieldErrors(err, 'Could not create a recovery code. Try again.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Panel
      header={<h2 className="text-lg font-semibold text-quotex-text">Recovery code</h2>}
      bodyClassName="p-6"
    >
      <div className="space-y-4 max-w-md">
        {code ? (
          <RecoveryCodeNotice
            code={code}
            doneLabel="I have written it down"
            onDone={() => setCode('')}
          />
        ) : (
          <>
            <p className="text-sm text-quotex-text-muted">
              If you forget your password, this code is how you get back in. Without the password
              and the code there is no way in.
            </p>
            {exists === false ? (
              <p
                role="note"
                className="rounded-lg border border-quotex-border bg-quotex-bg p-3 text-sm text-quotex-text"
              >
                You have no recovery code yet. Create one so a forgotten password cannot lock you
                out.
              </p>
            ) : null}
            <form onSubmit={onSubmit} noValidate className="space-y-4">
              <FormErrors errors={errors} fields={{ current_password: 'Current password' }} />
              <FormField
                label="Current password"
                htmlFor="recovery-password"
                required
                hint={exists ? 'The code you have now will stop working.' : undefined}
                error={errors.current_password?.join(' ')}
              >
                <input
                  id="recovery-password"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={inputClass}
                />
              </FormField>
              <button type="submit" disabled={saving} aria-busy={saving} className={btnPrimary}>
                {exists ? 'Create a new recovery code' : 'Create recovery code'}
              </button>
            </form>
          </>
        )}
      </div>
    </Panel>
  )
}

export default function AccountPage() {
  return (
    <div className="space-y-8">
      <PageHeader title="Account" description="Your password and recovery code" />
      <ChangePasswordPanel />
      <RecoveryCodePanel />
    </div>
  )
}
