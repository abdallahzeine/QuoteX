import { afterEach, describe, expect, it, vi } from 'vitest'
import { MAX_UPLOAD_BYTES, prepareImportFiles } from './compressUpload'
import * as pdfjsModule from './pdfjs'

vi.mock('./pdfjs', () => ({
  loadPdfjs: vi.fn(),
  sharedPdfWorker: vi.fn(),
}))

afterEach(() => {
  vi.restoreAllMocks()
  vi.clearAllMocks()
})

describe('prepareImportFiles (PDF)', () => {
  it('passes small PDFs through unchanged', async () => {
    const small = new File([new Uint8Array(100)], 'sheet.pdf', { type: 'application/pdf' })
    const result = await prepareImportFiles([small])
    expect(result).toEqual([small])
    expect(pdfjsModule.loadPdfjs).not.toHaveBeenCalled()
  })

  it('expands large PDFs with the shared pdf.js worker and destroys the document task', async () => {
    const destroy = vi.fn(async () => {})
    const fakeWorker = { destroyed: false }
    vi.mocked(pdfjsModule.sharedPdfWorker).mockReturnValue(fakeWorker as never)

    const getDocument = vi.fn(() => ({
      promise: Promise.resolve({
        numPages: 2,
        getPage: async () => ({
          getViewport: ({ scale }: { scale: number }) => ({ width: 600 * scale, height: 800 * scale }),
          render: () => ({ promise: Promise.resolve() }),
        }),
      }),
      destroy,
    }))
    vi.mocked(pdfjsModule.loadPdfjs).mockResolvedValue({ getDocument } as never)

    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as never)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((cb) => {
      cb(new Blob([new Uint8Array([0xff, 0xd8, 0xff])], { type: 'image/jpeg' }))
    })

    // Exceed MAX_UPLOAD_BYTES * 0.12 (3 MB) without allocating a giant real PDF
    const bigBytes = new Uint8Array(Math.ceil(MAX_UPLOAD_BYTES * 0.13))
    const bigPdf = new File([bigBytes], 'catalog.pdf', { type: 'application/pdf' })

    const out = await prepareImportFiles([bigPdf])
    expect(out).toHaveLength(2)
    expect(out.map((f) => f.name)).toEqual(['catalog-p1.jpg', 'catalog-p2.jpg'])
    expect(getDocument).toHaveBeenCalledWith(expect.objectContaining({ worker: fakeWorker }))
    expect(destroy).toHaveBeenCalledTimes(1)
  })
})
