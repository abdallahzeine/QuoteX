import type { ReactNode } from 'react'

type ChartPanelProps = {
  title: string
  description?: string
  titleClassName?: string
  headerRight?: ReactNode
  children: ReactNode
  className?: string
  bodyClassName?: string
}

export function ChartPanel({
  title,
  description,
  titleClassName = 'text-lg font-semibold text-quotex-text',
  headerRight,
  children,
  className = '',
  bodyClassName = 'p-3',
}: ChartPanelProps) {
  return (
    <div
      className={`bg-quotex-surface border border-quotex-border rounded-xl shadow-md overflow-hidden ${className}`.trim()}
    >
      <div className="bg-gradient-to-r from-quotex-bg to-quotex-surface p-3 sm:p-4 border-b border-quotex-border">
        <div className="flex flex-wrap items-center justify-between gap-3 min-w-0">
          <div className="min-w-0">
            <h2 className={titleClassName}>{title}</h2>
            {description ? (
              <p className="text-sm text-quotex-text-muted mt-1 break-words">{description}</p>
            ) : null}
          </div>
          {headerRight ? <div className="shrink-0">{headerRight}</div> : null}
        </div>
      </div>
      <div className={`min-w-0 ${bodyClassName}`.trim()}>{children}</div>
    </div>
  )
}
