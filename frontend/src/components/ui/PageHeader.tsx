import { createContext, use, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

// eslint-disable-next-line react-refresh/only-export-components -- portal target context
export const PageHeaderTargetContext = createContext<HTMLElement | null>(null)

type PageHeaderProps = {
  title: string
  description?: string
  leading?: ReactNode
  children?: ReactNode
}

export function PageHeader({ title, description, leading, children }: PageHeaderProps) {
  const target = use(PageHeaderTargetContext)
  const content = target ? (
    <div className="flex min-w-0 flex-1 flex-wrap items-center justify-between gap-3">
      {leading ? <div className="flex-none">{leading}</div> : null}
      {/* Below 16rem the actions wrap under the title instead of crushing it. */}
      <div className="min-w-0 flex-[1_1_16rem]">
        <h1 className="break-words text-xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-primary via-primary-light to-quotex-accent">
          {title}
        </h1>
        {description ? (
          <p className="break-words text-sm text-quotex-text-muted">{description}</p>
        ) : null}
      </div>
      {children ? <div className="flex max-w-full flex-wrap items-center gap-3">{children}</div> : null}
    </div>
  ) : (
    <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
      <div className="flex min-w-0 items-start gap-3">
        {leading ? <div className="shrink-0">{leading}</div> : null}
        <div className="min-w-0 space-y-2">
          <h1 className="break-words text-xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-primary via-primary-light to-quotex-accent">
            {title}
          </h1>
          {description ? (
            <p className="break-words text-sm text-quotex-text-muted">{description}</p>
          ) : null}
        </div>
      </div>
      {children ? <div className="flex flex-wrap gap-3">{children}</div> : null}
    </div>
  )

  return target ? createPortal(content, target) : content
}
