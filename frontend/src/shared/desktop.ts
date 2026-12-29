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

/** The installed app's version, as the shell knows it; null in a browser. */
export function getDesktopVersion(): Promise<string | null> {
  if (!isDesktopShell()) return Promise.resolve(null)
  return invokeDesktop<string>('plugin:app|version')
}

/** A PDF the shell saved; `id` is how to ask the shell to open it again. */
export type SavedPdf = { id: number; path: string }

/**
 * Let the user choose where to save a generated PDF. Resolves to where it went,
 * or null if they cancelled; rejects with the shell's message if saving failed.
 */
export function savePdfDesktop(
  bytes: Uint8Array<ArrayBuffer>,
  fileName: string,
): Promise<SavedPdf | null> {
  return invokeDesktop<SavedPdf | null>('save_pdf', {
    fileName,
    base64Data: bytesToBase64(bytes),
  })
}

/** Open a PDF saved in this run of the app. */
export function openSavedPdf(id: number): Promise<void> {
  return invokeDesktop<void>('open_saved_pdf', { id })
}

/** Show a PDF saved in this run of the app, selected in its folder. */
export function showSavedPdf(id: number): Promise<void> {
  return invokeDesktop<void>('show_saved_pdf', { id })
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
