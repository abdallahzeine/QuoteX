import { useEffect, useState } from 'react'
import { getCompany, type Company } from '../../../api/companies'

export type UseCompanyResult = {
  company: Company | null
  loading: boolean
  error: string | null
}

export function useCompany(companyId: number | null | undefined): UseCompanyResult {
  const requestedId = companyId ?? null
  const [company, setCompany] = useState<Company | null>(null)
  const [loading, setLoading] = useState(requestedId !== null)
  const [settledId, setSettledId] = useState<number | null>(requestedId)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    if (requestedId === null) {
      queueMicrotask(() => {
        if (cancelled) return
        setCompany(null)
        setLoading(false)
        setSettledId(null)
        setError(null)
      })
      return () => {
        cancelled = true
      }
    }

    queueMicrotask(() => {
      if (cancelled) return
      setCompany(null)
      setLoading(true)
      setSettledId(null)
      setError(null)
      getCompany(requestedId)
        .then((response) => {
          if (!cancelled) setCompany(response.data)
        })
        .catch(() => {
          if (cancelled) return
          // Company data is optional for printing; the document converters use
          // the company brief embedded in the document as a fallback.
          setCompany(null)
          setError('Failed to load company.')
        })
        .finally(() => {
          if (!cancelled) {
            setSettledId(requestedId)
            setLoading(false)
          }
        })
    })

    return () => {
      cancelled = true
    }
  }, [requestedId])

  if (requestedId === null) return { company: null, loading: false, error: null }

  return {
    company,
    loading: loading || settledId !== requestedId,
    error,
  }
}
