import { useEffect, useState, type ReactNode } from 'react'
import { isAxiosError } from 'axios'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { fetchMe, login as loginRequest, logout as logoutRequest } from '../api/auth'
import type { LoginPayload, User } from '../api/auth'
import { SessionContext, useSession, type Status } from './session'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<Status>('loading')

  useEffect(() => {
    let cancelled = false
    fetchMe()
      .then((res) => {
        if (cancelled) return
        setUser(res.data)
        setStatus('authenticated')
      })
      .catch((err: unknown) => {
        if (cancelled) return
        // 403 = anonymous session; anything else (incl. no response) = failure
        if (isAxiosError(err) && err.response?.status === 403) {
          setUser(null)
          setStatus('anonymous')
        } else {
          setUser(null)
          setStatus('error')
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function login(data: LoginPayload) {
    const res = await loginRequest(data)
    setUser(res.data)
    setStatus('authenticated')
  }

  async function logout() {
    await logoutRequest()
    setUser(null)
    setStatus('anonymous')
  }

  return (
    <SessionContext value={{ user, status, login, logout }}>{children}</SessionContext>
  )
}

export function RequireAuth() {
  const { status } = useSession()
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

  if (status === 'error') {
    return (
      <div className="min-h-screen flex items-center justify-center bg-quotex-bg text-quotex-error">
        Unable to reach the server. Refresh and try again.
      </div>
    )
  }

  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return <Outlet />
}
