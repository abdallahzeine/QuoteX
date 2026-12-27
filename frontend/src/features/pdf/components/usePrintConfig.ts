import { useEffect, useState } from 'react'
import {
  fetchPrintTemplate,
  type DocumentType,
  type TemplateConfig,
} from '../../../api/printTemplates'
import { apiErrorMessage } from '../../../shared/apiError'

type Result = {
  key: string
  config: TemplateConfig | null
  error: string | null
}

/** The effective template of a document type: the saved one, or the default. */
export function usePrintConfig(documentType: DocumentType) {
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<Result | null>(null)
  const key = `${documentType}:${attempt}`

  useEffect(() => {
    let cancelled = false
    fetchPrintTemplate(documentType)
      .then((response) => {
        if (!cancelled) setResult({ key, config: response.data.config, error: null })
      })
      .catch((error: unknown) => {
        if (cancelled) return
        const message = apiErrorMessage(error, 'Failed to load the PDF template.')
        setResult({ key, config: null, error: message })
      })
    return () => {
      cancelled = true
    }
  }, [documentType, key])

  const settled = result?.key === key ? result : null
  return {
    config: settled?.config ?? null,
    error: settled?.error ?? null,
    loading: settled === null,
    retry: () => setAttempt((value) => value + 1),
  }
}
