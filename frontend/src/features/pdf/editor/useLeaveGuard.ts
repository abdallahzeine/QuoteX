import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  confirmDesktopClose,
  onDesktopCloseRequested,
  registerDesktopUnsavedChanges,
} from '../../../shared/desktop'

/**
 * Holds back anything that would drop unsaved changes until the user agrees:
 * closing or reloading the tab/desktop window, in-app links, browser Back/Forward,
 * and any action passed to `attempt`. The app uses <BrowserRouter>, which has no
 * navigation blocker, so links and history are intercepted here.
 */
export function useLeaveGuard(dirty: boolean) {
  const navigate = useNavigate()
  const [pending, setPending] = useState<{ go: () => void } | null>(null)
  const letPopThrough = useRef(false)

  useEffect(() => {
    if (!dirty) return
    const here = window.location.pathname + window.location.search
    const position = () => (window.history.state as { idx?: number } | null)?.idx ?? 0
    const start = position()
    let returning = false

    function onBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = ''
    }

    function onClick(event: MouseEvent) {
      if (event.defaultPrevented || event.button !== 0) return
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      const link = (event.target as Element).closest<HTMLAnchorElement>('a[href]')
      if (!link || link.hasAttribute('download')) return
      if (link.target && link.target !== '_self') return
      const url = new URL(link.href)
      if (url.origin !== window.location.origin || url.pathname + url.search === here) return
      event.preventDefault()
      event.stopPropagation()
      setPending({ go: () => navigate(url.pathname + url.search + url.hash) })
    }

    // Capture listeners run before the router's own, so it never sees a
    // Back/Forward that is being undone.
    function onPopState(event: PopStateEvent) {
      if (letPopThrough.current) {
        letPopThrough.current = false
        return
      }
      if (returning) {
        returning = false
        event.stopImmediatePropagation()
        return
      }
      const delta = position() - start
      if (!delta) return
      event.stopImmediatePropagation()
      returning = true
      window.history.go(-delta)
      setPending({
        go: () => {
          letPopThrough.current = true
          window.history.go(delta)
        },
      })
    }

    const releaseDesktopDirty = registerDesktopUnsavedChanges()
    const stopDesktopClose = onDesktopCloseRequested(() => {
      setPending({
        go: () => {
          void confirmDesktopClose()
        },
      })
    })

    window.addEventListener('beforeunload', onBeforeUnload)
    window.addEventListener('popstate', onPopState, true)
    document.addEventListener('click', onClick, true)
    return () => {
      releaseDesktopDirty()
      stopDesktopClose()
      window.removeEventListener('beforeunload', onBeforeUnload)
      window.removeEventListener('popstate', onPopState, true)
      document.removeEventListener('click', onClick, true)
    }
  }, [dirty, navigate])

  return {
    asking: pending !== null,
    attempt(go: () => void) {
      if (dirty) setPending({ go })
      else go()
    },
    leave() {
      setPending(null)
      pending?.go()
    },
    stay: () => setPending(null),
  }
}
