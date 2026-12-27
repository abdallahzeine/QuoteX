// Shared pdf.js loader for both PDF preview and PDF product-import compression.
// Uses the legacy build so browsers lacking brand-new builtins (such as
// Map.prototype.getOrInsertComputed and Uint8Array.prototype.toBase64) still
// work, while shipping only one copy of pdf.js and its worker.

type PdfjsModule = typeof import('pdfjs-dist/legacy/build/pdf.mjs')
type PdfjsWorker = InstanceType<PdfjsModule['PDFWorker']>

let pdfjsPromise: Promise<PdfjsModule> | null = null
let worker: PdfjsWorker | null = null

export function loadPdfjs(): Promise<PdfjsModule> {
  pdfjsPromise ??= import('pdfjs-dist/legacy/build/pdf.mjs')
    .then((module) => {
      module.GlobalWorkerOptions.workerSrc = new URL(
        'pdfjs-dist/legacy/build/pdf.worker.min.mjs',
        import.meta.url,
      ).toString()
      return module
    })
    .catch((error: unknown) => {
      pdfjsPromise = null
      throw error
    })
  return pdfjsPromise
}

/**
 * One shared pdf.js worker reused across documents so previewing or importing
 * PDFs does not spawn and destroy a fresh worker every time. Returns undefined
 * when `pdfjs` is a lightweight test double without `PDFWorker`.
 */
export function sharedPdfWorker(pdfjs: Partial<PdfjsModule>): PdfjsWorker | undefined {
  if (typeof pdfjs.PDFWorker !== 'function') return undefined
  if (!worker || worker.destroyed) {
    worker = new pdfjs.PDFWorker()
  }
  return worker
}
