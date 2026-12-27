import { useEffect, useState } from 'react'
import type { TemplateConfig } from '../../../api/printTemplates'
import type { PdfDocumentModel } from '../types'
import { renderDocument, renderErrorMessage, type RenderedPdf } from './renderDocument'

type Settled = {
  config: TemplateConfig
  model: PdfDocumentModel
  attempt: number
  error: string | null
}

/**
 * Renders whenever `config` or `model` changes identity, after `delayMs` of
 * quiet. A newer change aborts the older render. The last good PDF stays
 * available while the next one is being made.
 */
export function useRenderedPdf(config: TemplateConfig, model: PdfDocumentModel, delayMs = 0) {
  const [attempt, setAttempt] = useState(0)
  const [pdf, setPdf] = useState<RenderedPdf | null>(null)
  const [settled, setSettled] = useState<Settled | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      renderDocument({ config, model }, controller.signal)
        .then((rendered) => {
          if (controller.signal.aborted) return
          setPdf(rendered)
          setSettled({ config, model, attempt, error: null })
        })
        .catch((error: unknown) => {
          if (controller.signal.aborted) return
          setSettled({ config, model, attempt, error: renderErrorMessage(error) })
        })
    }, delayMs)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [config, model, delayMs, attempt])

  const current =
    settled?.config === config && settled.model === model && settled.attempt === attempt

  return {
    pdf,
    rendering: !current,
    error: current ? settled.error : null,
    retry: () => setAttempt((value) => value + 1),
  }
}
