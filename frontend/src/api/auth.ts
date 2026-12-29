import { api } from './client'

export type User = {
  id: number
  username: string
}

export type LoginPayload = {
  username: string
  password: string
  remember_me: boolean
}

export type SetupPayload = {
  username: string
  password: string
  password_confirm: string
}

/** A new account comes with its recovery code, shown once. */
type SetupResult = User & { recovery_code: string }

type NewPassword = {
  password: string
  password_confirm: string
}

export type SetupStatus = {
  needs_setup: boolean
}

export function fetchMe() {
  return api.get<User>('/api/auth/me/')
}

export function fetchSetupStatus() {
  return api.get<SetupStatus>('/api/auth/setup/')
}

export function setupAccount(data: SetupPayload) {
  return api.post<SetupResult>('/api/auth/setup/', data)
}

export function login(data: LoginPayload) {
  return api.post<User>('/api/auth/login/', data)
}

export function logout() {
  return api.post('/api/auth/logout/')
}

export function changePassword(data: NewPassword & { current_password: string }) {
  return api.post('/api/auth/password/', data)
}

export function fetchRecoveryCodeStatus() {
  return api.get<{ exists: boolean }>('/api/auth/recovery-code/')
}

export function createRecoveryCode(current_password: string) {
  return api.post<{ recovery_code: string }>('/api/auth/recovery-code/', { current_password })
}

export function resetPassword(data: NewPassword & { username: string; recovery_code: string }) {
  return api.post<{ recovery_code: string }>('/api/auth/reset-password/', data)
}
