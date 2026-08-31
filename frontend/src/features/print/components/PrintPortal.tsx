import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

type PrintPortalProps = {
  children: ReactNode
  ready: boolean
}

export function PrintPortal({ children, ready }: PrintPortalProps) {
  const [container, setContainer] = useState<HTMLDivElement | null>(null)

  useEffect(() => {
    let cancelled = false

    if (!ready) {
      queueMicrotask(() => {
        if (!cancelled) setContainer(null)
      })
      return () => {
        cancelled = true
      }
    }

    const element = document.createElement('div')
    element.className = 'print-portal'
    element.style.position = 'fixed'
    element.style.left = '-99999px'
    element.style.top = '0'
    element.style.width = '210mm'
    document.body.appendChild(element)

    queueMicrotask(() => {
      if (!cancelled) setContainer(element)
    })

    return () => {
      cancelled = true
      element.remove()
      queueMicrotask(() => {
        setContainer((current) => (current === element ? null : current))
      })
    }
  }, [ready])

  return container ? createPortal(children, container) : null
}
