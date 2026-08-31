import { useEffect, useState } from 'react'
import {
  fetchPrintTemplate,
  type DocumentType,
  type PrintPresetConfig,
} from '../../../api/printTemplates'

export type UsePrintConfigResult = {
  config: PrintPresetConfig | null
  loading: boolean
}

export function usePrintConfig(documentType: DocumentType | null): UsePrintConfigResult {
  const [config, setConfig] = useState<PrintPresetConfig | null>(null)
  const [loading, setLoading] = useState(documentType !== null)
  const [settledType, setSettledType] = useState<DocumentType | null>(documentType)

  useEffect(() => {
    let cancelled = false

    if (documentType === null) {
      queueMicrotask(() => {
        if (cancelled) return
        setConfig(null)
        setLoading(false)
        setSettledType(null)
      })
      return () => {
        cancelled = true
      }
    }

    queueMicrotask(() => {
      if (cancelled) return
      setConfig(null)
      setLoading(true)
      setSettledType(null)
      fetchPrintTemplate(documentType)
        .then((response) => {
          if (cancelled) return
          // The backend already resolves the effective template: the user's
          // saved customization, or the built-in factory default.
          setConfig(response.data.config)
        })
        .catch(() => {
          if (!cancelled) setConfig(null)
        })
        .finally(() => {
          if (!cancelled) {
            setLoading(false)
            setSettledType(documentType)
          }
        })
    })

    return () => {
      cancelled = true
    }
  }, [documentType])

  if (documentType === null) return { config: null, loading: false }

  const ready = settledType === documentType
  return {
    config: ready ? config : null,
    loading: loading || !ready,
  }
}
