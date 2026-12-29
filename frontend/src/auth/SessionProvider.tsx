import { useEffect, useState, type ReactNode } from 'react'
import { isAxiosError } from 'axios'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import {
  fetchMe,
  fetchSetupStatus,
  login as loginRequest,
  logout as logoutRequest,
  setupAccount as setupRequest,
} from '../api/auth'
import type { LoginPayload, SetupPayload, User } from '../api/auth'
import { onSessionExpired } from '../api/client'
import { SessionContext, useSession, type Status } from './session'
import { Unreachable } from './Unreachable'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<Status>('loading')
  const [expired, setExpired] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let cancelled = false
    fetchMe()
      .then((res) => {
        if (cancelled) return
        setUser(res.data)
        setStatus('authenticated')
      })
      .catch(async (err: unknown) => {
        if (cancelled) return
        // Not signed in is an answer; anything else (incl. none) is a failure.
        const anonymous = isAxiosError(err) && err.response?.status === 403
        setUser(null)
        if (!anonymous) {
          setStatus('error')
          return
        }
        try {
          const setupRes = await fetchSetupStatus()
          if (cancelled) return
          setStatus(setupRes.data?.needs_setup ? 'setup' : 'anonymous')
        } catch {
          if (cancelled) return
          setStatus('anonymous')
        }
      })
    return () => {
      cancelled = true
    }
  }, [attempt])

  useEffect(() => {
    if (status !== 'authenticated') return
    const stop = onSessionExpired(() => {
      // Once only: the call below is refused for the same reason.
      stop()
      setUser(null)
      setExpired(true)
      setStatus('anonymous')
      // Renews the CSRF cookie the sign-in form needs, in case it went too.
      fetchMe().catch(() => {})
    })
    return stop
  }, [status])

  function retry() {
    setStatus('loading')
    setAttempt((n) => n + 1)
  }

  async function login(data: LoginPayload) {
    const res = await loginRequest(data)
    setUser(res.data)
    setExpired(false)
    setStatus('authenticated')
  }

  /** The account exists and is signed in; `enter` opens the app once the
   *  recovery code has been read. */
  async function setup(data: SetupPayload) {
    const { recovery_code: recoveryCode, ...account } = (await setupRequest(data)).data
    function enter() {
      setUser(account)
      setExpired(false)
      setStatus('authenticated')
    }
    return { recoveryCode, enter }
  }

  async function logout() {
    await logoutRequest()
    setUser(null)
    setStatus('anonymous')
  }

  return (
    <SessionContext value={{ user, status, expired, retry, login, setup, logout }}>
      {children}
    </SessionContext>
  )
}

export function RequireAuth() {
  const { status, retry } = useSession()
  const location = useLocation()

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

  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return <Outlet />
}
