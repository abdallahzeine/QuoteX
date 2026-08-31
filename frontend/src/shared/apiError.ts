import { isAxiosError } from 'axios'

export type FieldErrors = Record<string, string[]>

export type ParsedApiError = {
  message: string
  fields: FieldErrors
  messages: string[]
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
  return Object.entries(fields).flatMap(([key, msgs]) =>
    msgs.map((m) => (key === '__all__' || key === 'non_field_errors' ? m : `${key}: ${m}`)),
  )
}

/** Parse DRF/axios error bodies into message + optional field errors. */
export function parseApiError(
  err: unknown,
  fallback = 'Something went wrong.',
): ParsedApiError {
  if (!isAxiosError(err)) {
    return { message: fallback, fields: {}, messages: [fallback] }
  }

  const data = err.response?.data
  if (typeof data === 'string' && data.trim()) {
    return { message: data, fields: {}, messages: [data] }
  }

  if (data && typeof data === 'object') {
    const record = data as Record<string, unknown>
    if (typeof record.detail === 'string') {
      return { message: record.detail, fields: {}, messages: [record.detail] }
    }
    if (typeof record.error === 'string') {
      return { message: record.error, fields: {}, messages: [record.error] }
    }
    const fields = asFieldErrors(record)
    const messages = flattenFields(fields)
    if (messages.length) {
      return { message: messages.join(' '), fields, messages }
    }
  }

  return { message: fallback, fields: {}, messages: [fallback] }
}

/** Single-string helper used by most list/action catch blocks. */
export function apiErrorMessage(err: unknown, fallback: string): string {
  return parseApiError(err, fallback).message
}
