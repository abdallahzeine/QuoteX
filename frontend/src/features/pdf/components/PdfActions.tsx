import { useEffect, useRef, useState } from 'react'
import type { Company } from '../../../api/companies'
import type { DocumentType } from '../../../api/printTemplates'
import { btnPrimary, btnSecondary } from '../../../components/ui/classes'
import { useToast } from '../../../components/ui/ToastProvider'
import type { PdfDocumentModel, PdfRenderInput } from '../types'
import { downloadPdf } from './pdfOutput'
import { PdfPreviewDialog } from './PdfPreviewDialog'
import { renderDocument, renderErrorMessage } from './renderDocument'
import { useCompany } from './useCompany'
import { usePdfPrint } from './usePdfPrint'
import { usePrintConfig } from './usePrintConfig'

type PdfActionsProps = {
  documentType: DocumentType
  /** Company recorded on the document, if any. */
  companyId: number | null
  /** Turns the loaded document into what the PDF shows. */
  toModel: (company: Company | null) => PdfDocumentModel
  /** Heading of the preview, for example "Invoice INV-0001". */
  title: string
}

type Action = 'download' | 'print'

export function PdfActions({ documentType, companyId, toModel, title }: PdfActionsProps) {
  const toast = useToast()
  const { config, error, loading: configLoading, retry } = usePrintConfig(documentType)
  const { company, loading: companyLoading } = useCompany(companyId)
  const { print, notice } = usePdfPrint()
  const [busy, setBusy] = useState<Action | null>(null)
  const [preview, setPreview] = useState<PdfRenderInput | null>(null)
  const running = useRef<AbortController | null>(null)

  useEffect(() => () => running.current?.abort(), [])

  if (error) {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-2 text-sm text-quotex-error">
        <span>{error}</span>
        <button type="button" className={btnSecondary} onClick={retry}>
          Retry
        </button>
      </div>
    )
  }

  const loading = configLoading || companyLoading
  const disabled = loading || !config || busy !== null

  async function run(action: Action) {
    if (!config) return
    const controller = new AbortController()
    running.current = controller
    setBusy(action)
    try {
      const input = { config, model: toModel(company) }
      const { bytes, fileName } = await renderDocument(input, controller.signal)
      if (controller.signal.aborted) return
      if (action === 'download') downloadPdf(bytes, fileName)
      else await print(bytes)
    } catch (failure) {
      if (!controller.signal.aborted) {
        toast.error(renderErrorMessage(failure), { dedupe: false })
      }
    } finally {
      if (!controller.signal.aborted) setBusy(null)
    }
  }

  function openPreview() {
    if (!config) return
    try {
      setPreview({ config, model: toModel(company) })
    } catch (failure) {
      toast.error(renderErrorMessage(failure), { dedupe: false })
    }
  }

  const spinner = <span className="loading loading-spinner loading-sm" aria-hidden />

  return (
    <>
      <button
        type="button"
        className={btnPrimary}
        disabled={disabled}
        aria-busy={loading || busy === 'download'}
        onClick={() => void run('download')}
      >
        {loading || busy === 'download' ? spinner : null}
        Download PDF
      </button>
      <button type="button" className={btnSecondary} disabled={disabled} onClick={openPreview}>
        Preview
      </button>
      <button
        type="button"
        className={btnSecondary}
        disabled={disabled}
        aria-busy={busy === 'print'}
        onClick={() => void run('print')}
      >
        {busy === 'print' ? spinner : null}
        Print
      </button>
      {preview ? (
        <PdfPreviewDialog
          title={title}
          input={preview}
          notice={notice}
          onPrint={print}
          onClose={() => setPreview(null)}
        />
      ) : null}
    </>
  )
}
