import { isAxiosError } from 'axios'

export type FieldErrors = Record<string, string[]>

type ParsedApiError = {
  message: string
  fields: FieldErrors
  messages: string[]
}

const UNREACHABLE = "Can't reach QuoteX. Check that the app is still running, then try again."

/** Keys whose label is not the key with spaces. An empty label means the message
 *  is already a full sentence. */
const LABELS: Record<string, string> = {
  __all__: '',
  non_field_errors: '',
  items: '',
  customer: '',
  company_profile: 'Company',
  tax_profile: 'Tax profile',
  manfacturer: 'Manufacturer',
  add_no: 'Add No',
  base_url: 'Base URL',
  model_id: 'Model ID',
  api_key: 'API key',
}

function fieldLabel(key: string): string {
  if (key in LABELS) return LABELS[key]
  const words = key.replaceAll('_', ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** The server no longer knows who we are. A permission or CSRF refusal is also
 *  a 403, but carries no such code. */
export function isSessionExpired(err: unknown): boolean {
  if (!isAxiosError(err)) return false
  const data = err.response?.data as { code?: unknown } | undefined
  return err.response?.status === 403 && data?.code === 'not_authenticated'
}

function asFieldErrors(data: Record<string, unknown>): FieldErrors {
  const fields: FieldErrors = {}
  for (const [key, value] of Object.entries(data)) {
    if (key === 'detail' || key === 'error') continue
    if (Array.isArray(value)) fields[key] = value.map(String)
    else if (typeof value === 'string') fields[key] = [value]
  }
  return fields
}

function flattenFields(fields: FieldErrors): string[] {
  return Object.entries(fields).flatMap(([key, msgs]) => {
    const label = fieldLabel(key)
    return msgs.map((m) => (label ? `${label}: ${m}` : m))
  })
}

function single(message: string): ParsedApiError {
  return { message, fields: {}, messages: [message] }
}

/** Parse DRF/axios error bodies into message + optional field errors. */
export function parseApiError(
  err: unknown,
  fallback = 'Something went wrong.',
): ParsedApiError {
  if (!isAxiosError(err)) return single(fallback)
  // Nothing to say: the app is already on its way to the sign-in page.
  if (isSessionExpired(err)) return { message: '', fields: {}, messages: [] }
  if (!err.response) return single(UNREACHABLE)

  // A text body is an HTML error page or a traceback, never something to show.
  const data = err.response.data
  if (data && typeof data === 'object') {
    const record = data as Record<string, unknown>
    if (typeof record.detail === 'string') return single(record.detail)
    if (typeof record.error === 'string') return single(record.error)
    const fields = asFieldErrors(record)
    const messages = flattenFields(fields)
    if (messages.length) return { message: messages.join(' '), fields, messages }
  }

  return single(fallback)
}

/** Single-string helper used by most list/action catch blocks. */
export function apiErrorMessage(err: unknown, fallback: string): string {
  return parseApiError(err, fallback).message
}

/** Errors of a form save: per field where the server names one, the rest under
 *  `__all__`. */
export function apiFieldErrors(err: unknown, fallback: string): FieldErrors {
  const { message, fields } = parseApiError(err, fallback)
  if (Object.keys(fields).length) return fields
  return message ? { __all__: [message] } : {}
}
