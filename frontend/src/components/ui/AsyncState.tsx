import type { ReactNode } from 'react'
import { LoadError } from './LoadError'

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

  if (error) return <LoadError message={error} onRetry={onRetry} />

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
