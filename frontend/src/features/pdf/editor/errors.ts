import { isAxiosError } from 'axios'
import { apiErrorMessage } from '../../../shared/apiError'

/** The backend lists each rejected template value under `errors`. */
export function templateErrors(error: unknown, fallback: string): string[] {
  if (isAxiosError(error)) {
    const errors = (error.response?.data as { errors?: unknown } | undefined)?.errors
    if (Array.isArray(errors) && errors.length) return errors.map(String)
  }
  return [apiErrorMessage(error, fallback)]
}
