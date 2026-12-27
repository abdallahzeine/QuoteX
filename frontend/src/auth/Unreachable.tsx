import { LoadError } from '../components/ui/LoadError'

export function Unreachable({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-quotex-bg px-4">
      <LoadError
        message="Can't reach QuoteX. Check that the app is still running, then try again."
        onRetry={onRetry}
      />
    </div>
  )
}
