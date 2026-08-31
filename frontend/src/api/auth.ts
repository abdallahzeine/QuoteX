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

export function fetchMe() {
  return api.get<User>('/api/auth/me/')
}

export function login(data: LoginPayload) {
  return api.post<User>('/api/auth/login/', data)
}

export function logout() {
  return api.post('/api/auth/logout/')
}
