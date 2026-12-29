import { createContext, use } from 'react'
import type { LoginPayload, SetupPayload, User } from '../api/auth'

export type Status = 'loading' | 'authenticated' | 'anonymous' | 'setup' | 'error'

type SessionValue = {
  user: User | null
  status: Status
  /** True when a signed-in session ended underneath the app. */
  expired: boolean
  /** Ask the server again who is signed in, after it could not be reached. */
  retry: () => void
  login: (data: LoginPayload) => Promise<void>
  setup: (data: SetupPayload) => Promise<{ recoveryCode: string; enter: () => void }>
  logout: () => Promise<void>
}

export const SessionContext = createContext<SessionValue | null>(null)

export function useSession() {
  const ctx = use(SessionContext)
  if (!ctx) throw new Error('useSession must be used within SessionProvider')
  return ctx
}
