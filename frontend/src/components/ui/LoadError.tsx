import type { ReactNode } from 'react'
import { btnSecondary } from './classes'

type LoadErrorProps = {
  message: string
  onRetry?: () => void
  /** Extra actions next to Retry, e.g. a back link. */
  children?: ReactNode
}

/** A page or list that could not be loaded. Stays until it is retried. */
export function LoadError({
  message,
  onRetry = () => window.location.reload(),
  children,
}: LoadErrorProps) {
  return (
    <div className="py-16 text-center space-y-4">
      <p className="text-quotex-error break-words" role="alert">
        {message}
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <button type="button" onClick={onRetry} className={btnSecondary}>
          Retry
        </button>
        {children}
      </div>
    </div>
  )
}
