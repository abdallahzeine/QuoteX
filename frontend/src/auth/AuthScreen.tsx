import type { ReactNode } from 'react'

type Props = {
  title: string
  intro?: string
  children: ReactNode
}

/** The page around the sign-in, setup and forgotten-password forms. */
export function AuthScreen({ title, intro, children }: Props) {
  return (
    <div
      className="min-h-screen flex items-center justify-center py-12 px-4 sm:px-6 lg:px-8 text-quotex-text"
      style={{ background: 'linear-gradient(135deg, #f4f1ee 0%, #a63b3a 100%)' }}
    >
      <div className="max-w-md w-full space-y-8">
        <div className="text-center">
          <div className="flex justify-center mb-4">
            <img src="/logo/QuoteX.svg" alt="QuoteX Logo" className="h-16" />
          </div>
          <p className="text-quotex-text-muted">Quotes &amp; Delivery Notes</p>
          <h2 className="mt-6 text-xl font-semibold text-quotex-text">{title}</h2>
          {intro ? <p className="mt-1 text-sm text-quotex-text-muted">{intro}</p> : null}
        </div>
        {children}
      </div>
    </div>
  )
}
