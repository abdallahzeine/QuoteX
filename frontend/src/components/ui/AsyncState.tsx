import { useEffect, useRef, type ReactNode } from 'react'
import { useToast } from './ToastProvider'

type AsyncStateProps = {
  loading?: boolean
  error?: string | null
  empty?: boolean
  children: ReactNode
  loadingLabel?: string
  emptyContent?: ReactNode
  onRetry?: () => void
  className?: string
}

export function AsyncState({
  loading = false,
  error = null,
  empty = false,
  children,
  loadingLabel = 'Loading…',
  emptyContent,
  onRetry,
  className = '',
}: AsyncStateProps) {
  const toast = useToast()
  const lastError = useRef<string | null>(null)

  useEffect(() => {
    if (!error) {
      lastError.current = null
      return
    }
    if (error === lastError.current) return
    lastError.current = error
    toast.error(error)
  }, [error, toast])

  if (loading) {
    return (
      <div
        className={`py-12 text-center text-quotex-text-muted ${className}`.trim()}
        role="status"
        aria-live="polite"
        aria-label={loadingLabel}
      >
        <span className="loading loading-spinner loading-md text-primary" aria-hidden />
      </div>
    )
  }

  if (error) {
    return (
      <div className={`space-y-3 ${className}`.trim()}>
        {onRetry ? (
          <div className="text-center">
            <button
              type="button"
              onClick={onRetry}
              className="btn btn-sm border border-quotex-border text-quotex-text hover:bg-quotex-bg"
            >
              Retry
            </button>
          </div>
        ) : null}
      </div>
    )
  }

  if (empty) {
    return (
      <div className={`py-12 text-center ${className}`.trim()}>
        {emptyContent ?? (
          <p className="text-quotex-text-muted">Nothing here yet.</p>
        )}
      </div>
    )
  }

  return <>{children}</>
}