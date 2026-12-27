import { useEffect, useEffectEvent, useState } from 'react'
import { apiErrorMessage } from './apiError'

type Found<T> = { results: T[]; total: number }

/** The type-to-search behind the picker windows. `filter` is any second control
 *  that changes what `load` returns. */
export function useSelectorSearch<T>(
  load: (search: string) => Promise<{ data: Found<T> }>,
  failure: string,
  filter = '',
) {
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [fetched, setFetched] = useState<(Found<T> & { key: string; error: string | null }) | null>(
    null,
  )
  const key = JSON.stringify([debounced, filter, attempt])
  const current = fetched?.key === key ? fetched : null

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search), 300)
    return () => clearTimeout(timer)
  }, [search])

  const run = useEffectEvent((isStale: () => boolean) => {
    load(debounced)
      .then((res) => {
        if (!isStale()) setFetched({ ...res.data, key, error: null })
      })
      .catch((err: unknown) => {
        if (!isStale()) {
          setFetched({ results: [], total: 0, key, error: apiErrorMessage(err, failure) })
        }
      })
  })
  useEffect(() => {
    let stale = false
    run(() => stale)
    return () => {
      stale = true
    }
  }, [key])

  return {
    search,
    setSearch,
    loading: !current,
    results: current?.results ?? [],
    total: current?.total ?? 0,
    error: current?.error ?? null,
    retry: () => setAttempt((n) => n + 1),
  }
}
