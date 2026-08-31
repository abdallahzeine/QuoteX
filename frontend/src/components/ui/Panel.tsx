import type { ReactNode } from 'react'

type PanelProps = {
  children: ReactNode
  header?: ReactNode
  className?: string
  bodyClassName?: string
  /** When true, body gets p-6 padding (filter cards, etc.). */
  padded?: boolean
}

export function Panel({
  children,
  header,
  className = '',
  bodyClassName = '',
  padded = false,
}: PanelProps) {
  return (
    <div
      className={`bg-quotex-surface border border-quotex-border rounded-xl shadow-lg overflow-hidden ${className}`.trim()}
    >
      {header ? (
        <div className="bg-gradient-to-r from-quotex-bg to-quotex-surface p-4 border-b border-quotex-border">
          {header}
        </div>
      ) : null}
      <div className={`${padded ? 'p-6' : ''} ${bodyClassName}`.trim()}>{children}</div>
    </div>
  )
}
