/**
 * Minimal bridge to the QuoteX Tauri 2 desktop shell.
 *
 * Uses Tauri's injected `window.__TAURI_INTERNALS__.invoke` directly so no
 * extra npm packages are needed. Outside the desktop shell (dev browser and
 * Vitest), every helper degrades cleanly to a no-op or browser fallback.
 */

type TauriInternals = {
  invoke: <T = unknown>(cmd: string, args?: Record<string, unknown>) => Promise<T>
}

declare global {
  interface Window {
    __TAURI_INTERNALS__?: TauriInternals
  }
}

export type DesktopSavedPdf = {
  fileName: string
  path: string
}

export const DESKTOP_CLOSE_REQUESTED_EVENT = 'quotex:close-requested'

export function isDesktopShell(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.__TAURI_INTERNALS__?.invoke === 'function'
  )
}

function invokeDesktop<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const internals = window.__TAURI_INTERNALS__
  if (!internals || typeof internals.invoke !== 'function') {
    return Promise.reject(new Error('Desktop shell is not available.'))
  }
  return internals.invoke<T>(cmd, args)
}

function bytesToBase64(bytes: Uint8Array): string {
  const chunkSize = 0x8000
  const chunks: string[] = []
  for (let i = 0; i < bytes.length; i += chunkSize) {
    chunks.push(String.fromCharCode(...bytes.subarray(i, i + chunkSize)))
  }
  return btoa(chunks.join(''))
}

/** Save a generated PDF directly into the user's Downloads folder via the shell. */
export function savePdfDesktop(
  bytes: Uint8Array<ArrayBuffer>,
  fileName: string,
): Promise<DesktopSavedPdf> {
  return invokeDesktop<DesktopSavedPdf>('save_pdf_to_downloads', {
    fileName,
    base64Data: bytesToBase64(bytes),
  })
}

let dirtyGuardCount = 0

function syncDirtyState() {
  if (!isDesktopShell()) return
  void invokeDesktop('set_unsaved_changes', { dirty: dirtyGuardCount > 0 }).catch(() => {})
}

/** Tell the desktop shell that the current view has unsaved changes. */
export function registerDesktopUnsavedChanges(): () => void {
  dirtyGuardCount += 1
  syncDirtyState()
  let released = false
  return () => {
    if (released) return
    released = true
    dirtyGuardCount = Math.max(0, dirtyGuardCount - 1)
    syncDirtyState()
  }
}

/** Subscribe to window close requests forwarded by the desktop shell when dirty. */
export function onDesktopCloseRequested(listener: () => void): () => void {
  if (typeof window === 'undefined') return () => {}
  window.addEventListener(DESKTOP_CLOSE_REQUESTED_EVENT, listener)
  return () => window.removeEventListener(DESKTOP_CLOSE_REQUESTED_EVENT, listener)
}

/** Tell the desktop shell the user confirmed discarding unsaved changes and closing. */
export function confirmDesktopClose(): Promise<void> {
  if (!isDesktopShell()) return Promise.resolve()
  return invokeDesktop<void>('confirm_close_window')
}
