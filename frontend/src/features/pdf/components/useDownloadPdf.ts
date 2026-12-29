import { useCallback } from 'react'
import { useToast } from '../../../components/ui/ToastProvider'
import { openSavedPdf, showSavedPdf } from '../../../shared/desktop'
import { downloadPdf } from './pdfOutput'

/** Download a PDF, saying where it went or why it could not be saved. Cancelling says nothing. */
export function useDownloadPdf() {
  const toast = useToast()
  return useCallback(
    async (bytes: Uint8Array<ArrayBuffer>, fileName: string) => {
      // The shell rejects with its message as a plain string.
      const failed = (failure: unknown) =>
        toast.error(failure instanceof Error ? failure.message : String(failure), {
          dedupe: false,
        })
      try {
        const saved = await downloadPdf(bytes, fileName)
        if (!saved) return
        toast.success(`Saved to ${saved.path}`, {
          dedupe: false,
          actions: [
            { label: 'Open', onClick: () => void openSavedPdf(saved.id).catch(failed) },
            { label: 'Show in folder', onClick: () => void showSavedPdf(saved.id).catch(failed) },
          ],
        })
      } catch (failure) {
        failed(failure)
      }
    },
    [toast],
  )
}
