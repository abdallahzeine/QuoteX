// Handing finished PDF bytes to the browser or desktop shell: as a download,
// or to the print dialog.

import { isDesktopShell, savePdfDesktop, type SavedPdf } from '../../../shared/desktop'

const REVOKE_DELAY_MS = 60_000
const FRAME_TIMEOUT_MS = 10_000

function pdfUrl(bytes: Uint8Array<ArrayBuffer>) {
  return URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
}

/**
 * In the desktop app, the saved file (null if cancelled). A browser handles the
 * download itself, so there it is always null.
 */
export async function downloadPdf(
  bytes: Uint8Array<ArrayBuffer>,
  fileName: string,
): Promise<SavedPdf | null> {
  if (isDesktopShell()) {
    return savePdfDesktop(bytes, fileName)
  }

  const url = pdfUrl(bytes)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Some browsers read the URL after click() returns.
  window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_DELAY_MS)
  return null
}

/** How the PDF reached the user. */
type PrintOutcome =
  | { kind: 'dialog' }
  | { kind: 'tab' }
  /** The browser blocked the new tab; `open` must run from a click. */
  | { kind: 'blocked'; open: () => boolean }
  | { kind: 'cancelled' }

export type PrintJob = {
  outcome: Promise<PrintOutcome>
  /** Removes the frame and URL. Call only once the print dialog is closed. */
  dispose: () => void
}

/**
 * Prints the PDF itself through a hidden frame. There is no reliable event for
 * "the print dialog closed" with a PDF, so the frame stays until the caller
 * disposes of the job (the next print, or leaving the page).
 */
export function printPdf(bytes: Uint8Array<ArrayBuffer>): PrintJob {
  const url = pdfUrl(bytes)
  let frame: HTMLIFrameElement | null = null
  let timer = 0
  let inTab = false
  let disposed = false
  let settle: (outcome: PrintOutcome) => void = () => {}

  const outcome = new Promise<PrintOutcome>((resolve) => {
    settle = resolve
  })

  function removeFrame() {
    window.clearTimeout(timer)
    frame?.remove()
    frame = null
  }

  function openTab() {
    if (disposed) return false
    inTab = window.open(url, '_blank') !== null
    return inTab
  }

  function fallBack() {
    if (disposed) return
    removeFrame()
    settle(openTab() ? { kind: 'tab' } : { kind: 'blocked', open: openTab })
  }

  if (navigator.pdfViewerEnabled === false) {
    // A frame would only download the file here.
    queueMicrotask(() => {
      if (!disposed) fallBack()
    })
  } else {
    frame = document.createElement('iframe')
    frame.title = 'PDF to print'
    frame.setAttribute('aria-hidden', 'true')
    frame.tabIndex = -1
    // Not display:none: browsers print a blank page from an undisplayed frame.
    frame.style.cssText =
      'position:fixed;right:0;bottom:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none'
    frame.addEventListener('load', () => {
      if (disposed) return
      window.clearTimeout(timer)
      try {
        const target = frame?.contentWindow
        if (!target) throw new Error('No print frame.')
        target.focus()
        target.print()
        settle({ kind: 'dialog' })
      } catch {
        fallBack()
      }
    })
    frame.src = url
    timer = window.setTimeout(fallBack, FRAME_TIMEOUT_MS)
    document.body.appendChild(frame)
  }

  return {
    outcome,
    dispose() {
      if (disposed) return
      disposed = true
      removeFrame()
      // A tab that was just opened may still be reading the URL.
      if (inTab) window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_DELAY_MS)
      else URL.revokeObjectURL(url)
      settle({ kind: 'cancelled' })
    },
  }
}
