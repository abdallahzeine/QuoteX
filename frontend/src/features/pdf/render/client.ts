// The browser entry: one worker, started the first time a PDF is needed. The
// engine, the fonts and the document live in the worker, outside the main bundle.
import type { PdfRenderInput, RenderPdf } from '../types'
import { loadLogo } from './logo'
import type { WorkerRequest, WorkerResponse } from './protocol'

export { pdfFileName } from './fileName'

type WorkerLike = {
  postMessage: (message: WorkerRequest) => void
  terminate: () => void
  onmessage: ((event: MessageEvent<WorkerResponse>) => void) | null
  onerror: ((event: ErrorEvent) => void) | null
  onmessageerror: ((event: MessageEvent) => void) | null
}

type Pending = {
  resolve: (bytes: Uint8Array<ArrayBuffer>) => void
  reject: (error: Error) => void
}

type Dependencies = {
  createWorker: () => WorkerLike
  loadLogo: (url: string, signal?: AbortSignal) => Promise<Uint8Array | null>
}

const aborted = () => new DOMException('The PDF was cancelled.', 'AbortError')

/** Only a logo the document prints is worth loading. */
const logoUrl = ({ config, model }: PdfRenderInput) =>
  config.fields['company.logo']?.visible &&
  config.sections.some((section) => section.id === 'header' && section.visible)
    ? model.company.logoUrl
    : null

export function createPdfClient({ createWorker, loadLogo }: Dependencies): RenderPdf {
  let worker: WorkerLike | null = null
  let nextId = 0
  const pending = new Map<number, Pending>()

  /** Fails everything in flight and drops the worker; the next request starts a new one. */
  function crash(broken: WorkerLike, message: string) {
    if (worker !== broken) return
    worker = null
    broken.terminate()
    const waiting = [...pending.values()]
    pending.clear()
    for (const { reject } of waiting) reject(new Error(message))
  }

  function start(): WorkerLike {
    if (worker) return worker
    const created = createWorker()
    created.onmessage = ({ data }) => {
      const request = pending.get(data.id)
      if (!request) return
      pending.delete(data.id)
      if (data.ok) return request.resolve(data.bytes)
      const error = new Error(data.error.message)
      error.name = data.error.name
      request.reject(error)
    }
    created.onerror = (event) => crash(created, event.message || 'The PDF engine stopped.')
    created.onmessageerror = () => crash(created, 'The PDF engine sent an unreadable reply.')
    worker = created
    return created
  }

  return async function renderPdf(input, options) {
    const signal = options?.signal
    if (signal?.aborted) throw aborted()
    const url = logoUrl(input)
    const logo = url ? await loadLogo(url, signal).catch(() => null) : null
    if (signal?.aborted) throw aborted()

    const id = ++nextId
    const target = start()
    return new Promise<Uint8Array<ArrayBuffer>>((resolve, reject) => {
      const onAbort = () => {
        pending.delete(id)
        target.postMessage({ type: 'abort', id })
        reject(aborted())
      }
      signal?.addEventListener('abort', onAbort, { once: true })
      const settle = () => signal?.removeEventListener('abort', onAbort)
      pending.set(id, {
        resolve: (bytes) => (settle(), resolve(bytes)),
        reject: (error) => (settle(), reject(error)),
      })
      try {
        target.postMessage({ type: 'render', id, input, logo })
      } catch (error) {
        pending.delete(id)
        settle()
        reject(error instanceof Error ? error : new Error(String(error)))
      }
    })
  }
}

export const renderPdf: RenderPdf = createPdfClient({
  createWorker: () => new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' }),
  loadLogo,
})
