import { useEffect, useEffectEvent, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'

const storageKey = (path: string) => `quotex:list:${path}`

/** A list page keeps its page number, search and filters in the URL, so that
 *  Back and reload return to the same view. */
export function useListParams() {
  const [params, setParams] = useSearchParams()
  const { pathname, search } = useLocation()

  useEffect(() => {
    sessionStorage.setItem(storageKey(pathname), search)
  }, [pathname, search])

  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)
  const get = (key: string) => params.get(key) ?? ''

  /** Empty values and page 1 are left out of the URL. Changing anything but the
   *  page goes back to page 1. */
  function update(changes: Record<string, string | number>, options?: { replace?: boolean }) {
    const next = new URLSearchParams(params)
    if (!('page' in changes)) next.delete('page')
    for (const [key, value] of Object.entries(changes)) {
      if (value === '' || (key === 'page' && value === 1)) next.delete(key)
      else next.set(key, String(value))
    }
    if (next.toString() !== params.toString()) setParams(next, options)
  }

  return { get, page, update }
}

/** The address of a list as the user last left it, for "back to list" links. */
export function listPath(path: string): string {
  return path + (sessionStorage.getItem(storageKey(path)) ?? '')
}

/** Text of a search box whose applied value lives in the URL. With a delay it
 *  applies by itself once typing pauses. */
export function useSearchBox(applied: string, apply: (query: string) => void, delay?: number) {
  const [input, setInput] = useState(applied)
  const [seen, setSeen] = useState(applied)
  if (applied !== seen) {
    setSeen(applied)
    // Back/forward changed it. Typed text that already matches is left alone.
    if (applied !== input.trim()) setInput(applied)
  }

  const applyTyped = useEffectEvent(() => {
    if (input.trim() !== applied) apply(input.trim())
  })
  useEffect(() => {
    if (delay === undefined) return
    const timer = setTimeout(() => applyTyped(), delay)
    return () => clearTimeout(timer)
  }, [input, delay])

  return [input, setInput] as const
}

/** Filter fields being edited, reset whenever the applied filters change. */
export function useDraft<T>(applied: T) {
  const key = JSON.stringify(applied)
  const [draft, setDraft] = useState(applied)
  const [seen, setSeen] = useState(key)
  if (key !== seen) {
    setSeen(key)
    setDraft(applied)
  }
  return [draft, setDraft] as const
}
