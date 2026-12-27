import { useEffect, useState } from 'react'
import { getCompany, type Company } from '../../../api/companies'

/**
 * The full company record behind a document. It is optional: when it cannot be
 * loaded the adapters fall back to the company brief inside the document, so a
 * failure settles with `company: null` and never blocks the PDF.
 */
export function useCompany(companyId: number | null) {
  const [result, setResult] = useState<{ id: number; company: Company | null } | null>(null)

  useEffect(() => {
    if (companyId === null) return
    let cancelled = false
    getCompany(companyId)
      .then((response) => {
        if (!cancelled) setResult({ id: companyId, company: response.data })
      })
      .catch(() => {
        if (!cancelled) setResult({ id: companyId, company: null })
      })
    return () => {
      cancelled = true
    }
  }, [companyId])

  const settled = companyId !== null && result?.id === companyId
  return {
    company: settled ? result.company : null,
    loading: companyId !== null && !settled,
  }
}
