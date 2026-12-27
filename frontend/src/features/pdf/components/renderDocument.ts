import type { PdfRenderInput } from '../types'

export type RenderedPdf = {
  bytes: Uint8Array<ArrayBuffer>
  fileName: string
}

/** Loads the engine on first use, so pages that never make a PDF don't pay for it. */
export async function renderDocument(
  input: PdfRenderInput,
  signal: AbortSignal,
): Promise<RenderedPdf> {
  const { renderPdf, pdfFileName } = await import('../render/client')
  signal.throwIfAborted()
  const bytes = await renderPdf(input, { signal })
  return { bytes, fileName: pdfFileName(input) }
}

export function renderErrorMessage(error: unknown) {
  const detail = error instanceof Error ? error.message : ''
  return detail ? `Failed to create the PDF. ${detail}` : 'Failed to create the PDF.'
}
