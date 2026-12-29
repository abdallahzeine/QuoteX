import { useEffect, useRef, useState } from 'react'
import { useToast } from '../../../components/ui/ToastProvider'
import { printPdf, type PrintJob } from './pdfOutput'

const TOAST_KEY = 'pdf-print'

export type PrintNotice = {
  message: string
  /** Set when the user has to open the PDF themselves. */
  open?: () => void
}

/**
 * One print job at a time, cleaned up by the next one or on unmount. The notice
 * is also returned because toasts are hidden behind a modal dialog.
 */
export function usePdfPrint() {
  const toast = useToast()
  const job = useRef<PrintJob | null>(null)
  const [notice, setNotice] = useState<PrintNotice | null>(null)

  useEffect(
    () => () => {
      job.current?.dispose()
      job.current = null
    },
    [],
  )

  async function print(bytes: Uint8Array<ArrayBuffer>) {
    job.current?.dispose()
    toast.dismiss(TOAST_KEY)
    setNotice(null)
    const next = printPdf(bytes)
    job.current = next
    const outcome = await next.outcome

    if (outcome.kind === 'tab') {
      const message = 'The PDF opened in a new tab. Print it from there.'
      setNotice({ message })
      toast.info(message)
    } else if (outcome.kind === 'blocked') {
      const message = 'This browser could not open the print dialog.'
      const open = () => void outcome.open()
      setNotice({ message, open })
      toast.warning(message, {
        key: TOAST_KEY,
        persistent: true,
        actions: [{ label: 'Open PDF', onClick: open }],
      })
    }
  }

  return { print, notice }
}
