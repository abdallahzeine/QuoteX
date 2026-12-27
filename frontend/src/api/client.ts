import axios from 'axios'
import { isSessionExpired } from '../shared/apiError'

export const api = axios.create({
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
  // The server counts days (date filters) in this PC's time zone.
  headers: { 'X-Time-Zone': Intl.DateTimeFormat().resolvedOptions().timeZone },
})

const expiryListeners = new Set<() => void>()

/** Be told when any call reports that the session is gone. */
export function onSessionExpired(listener: () => void): () => void {
  expiryListeners.add(listener)
  return () => expiryListeners.delete(listener)
}

api.interceptors.response.use(undefined, (error: unknown) => {
  if (isSessionExpired(error)) expiryListeners.forEach((listener) => listener())
  return Promise.reject(error)
})
