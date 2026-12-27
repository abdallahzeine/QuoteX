import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { btnPrimary, btnSecondary } from '../../../components/ui/classes'
import { useToast } from '../../../components/ui/ToastProvider'
import type { PdfRenderInput } from '../types'
import { PdfPreview } from './PdfPreview'
import { downloadPdf } from './pdfOutput'
import { renderErrorMessage } from './renderDocument'
import type { PrintNotice } from './usePdfPrint'
import { useRenderedPdf } from './useRenderedPdf'

type PdfPreviewDialogProps = {
  title: string
  input: PdfRenderInput
  notice: PrintNotice | null
  onPrint: (bytes: Uint8Array<ArrayBuffer>) => Promise<void>
  onClose: () => void
}

export function PdfPreviewDialog({
  title,
  input,
  notice,
  onPrint,
  onClose,
}: PdfPreviewDialogProps) {
  const toast = useToast()
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [printing, setPrinting] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const { pdf, rendering, error, retry } = useRenderedPdf(input.config, input.model)

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  async function print() {
    if (!pdf) return
    setPrinting(true)
    await onPrint(pdf.bytes)
    setPrinting(false)
  }

  async function download() {
    if (!pdf) return
    setDownloading(true)
    try {
      const saved = await downloadPdf(pdf.bytes, pdf.fileName)
      if (saved) {
        toast.success(`Saved ${saved.fileName} to Downloads.`, { dedupe: false })
      }
    } catch (failure) {
      toast.error(renderErrorMessage(failure), { dedupe: false })
    } finally {
      setDownloading(false)
    }
  }

  return createPortal(
    <dialog
      ref={dialogRef}
      className="modal backdrop-blur-sm"
      aria-labelledby="pdf-preview-title"
      aria-modal="true"
      onClose={onClose}
    >
      <div className="modal-box flex max-h-[92dvh] w-11/12 max-w-4xl flex-col gap-3 rounded-xl border border-quotex-border bg-quotex-surface p-4 shadow-2xl">
        <div className="flex items-center justify-between gap-3">
          <h2 id="pdf-preview-title" className="min-w-0 break-words text-lg font-bold text-quotex-text">
            {title}
          </h2>
          <button
            type="button"
            className="btn btn-ghost btn-sm btn-circle shrink-0"
            aria-label="Close preview"
            onClick={() => dialogRef.current?.close()}
          >
            ✕
          </button>
        </div>

        {error ? (
          <div role="alert" className="flex flex-wrap items-center gap-2 text-sm text-quotex-error">
            <span>{error}</span>
            <button type="button" className={`${btnSecondary} btn-sm`} onClick={retry}>
              Retry
            </button>
          </div>
        ) : null}
        {notice ? (
          <div role="status" className="flex flex-wrap items-center gap-2 text-sm text-quotex-text">
            <span>{notice.message}</span>
            {notice.open ? (
              <button type="button" className={`${btnSecondary} btn-sm`} onClick={notice.open}>
                Open PDF
              </button>
            ) : null}
          </div>
        ) : null}

        <PdfPreview
          data={pdf?.bytes ?? null}
          label={`${title} preview`}
          updating={rendering}
          className="h-[65dvh]"
        />

        <div className="flex flex-wrap justify-end gap-2">
          <button
            type="button"
            className={btnSecondary}
            disabled={!pdf || printing}
            onClick={() => void print()}
          >
            {printing ? <span className="loading loading-spinner loading-sm" aria-hidden /> : null}
            Print
          </button>
          <button
            type="button"
            className={btnPrimary}
            disabled={!pdf || downloading}
            onClick={() => void download()}
          >
            {downloading ? <span className="loading loading-spinner loading-sm" aria-hidden /> : null}
            Download PDF
          </button>
        </div>
      </div>
    </dialog>,
    document.body,
  )
}
