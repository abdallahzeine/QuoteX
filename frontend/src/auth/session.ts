import { createContext, use } from 'react'
import type { LoginPayload, User } from '../api/auth'

export type Status = 'loading' | 'authenticated' | 'anonymous' | 'error'

export type SessionValue = {
  user: User | null
  status: Status
  login: (data: LoginPayload) => Promise<void>
  logout: () => Promise<void>
}

export const SessionContext = createContext<SessionValue | null>(null)

export function useSession() {
  const ctx = use(SessionContext)
  if (!ctx) throw new Error('useSession must be used within SessionProvider')
  return ctx
}
