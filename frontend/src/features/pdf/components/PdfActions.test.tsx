import { StrictMode } from 'react'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchPrintTemplate } from '../../../api/printTemplates'
import { ToastProvider } from '../../../components/ui/ToastProvider'
import { renderPdf } from '../render/client'
import { PdfActions } from './PdfActions'
import { PdfPreview } from './PdfPreview'
import { printPdf } from './pdfOutput'
import { loadPdfjs } from '../../../shared/pdfjs'
import { fakePdfjs, testConfig, testModel, testResponse } from './testSupport'

vi.mock('../../../api/printTemplates', () => ({ fetchPrintTemplate: vi.fn() }))
vi.mock('../render/client', () => ({
  renderPdf: vi.fn(),
  pdfFileName: () => 'Quotation-Q-1-Acme.pdf',
}))
vi.mock('../../../shared/pdfjs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../shared/pdfjs')>()),
  loadPdfjs: vi.fn(),
}))

const config = testConfig()
const model = testModel()
const bytes = new Uint8Array([37, 80, 68, 70])

let frameWindow: { focus: ReturnType<typeof vi.fn>; print: ReturnType<typeof vi.fn> }
let openWindow: ReturnType<typeof vi.fn>
let clickedLinks: { href: string; download: string }[]
let urls = 0

beforeEach(() => {
  urls = 0
  clickedLinks = []
  URL.createObjectURL = vi.fn(() => `blob:pdf-${(urls += 1)}`)
  URL.revokeObjectURL = vi.fn()
  frameWindow = { focus: vi.fn(), print: vi.fn() }
  vi.spyOn(HTMLIFrameElement.prototype, 'contentWindow', 'get').mockImplementation(
    () => frameWindow as unknown as Window,
  )
  openWindow = vi.fn(() => ({}))
  vi.stubGlobal('open', openWindow)
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    clickedLinks.push({ href: this.href, download: this.download })
  })
  vi.mocked(fetchPrintTemplate).mockResolvedValue({ data: testResponse(config) } as never)
  vi.mocked(renderPdf).mockResolvedValue(bytes)
  vi.mocked(loadPdfjs).mockResolvedValue(fakePdfjs(2) as never)
})

afterEach(() => {
  delete window.__TAURI_INTERNALS__
  cleanup()
  vi.restoreAllMocks()
  vi.clearAllMocks()
  vi.unstubAllGlobals()
  document.querySelectorAll('iframe').forEach((frame) => frame.remove())
  Reflect.deleteProperty(navigator, 'pdfViewerEnabled')
})

function setup(toModel = vi.fn(() => model)) {
  const view = render(
    <StrictMode>
      <ToastProvider>
        <PdfActions documentType="quote" title="Quote #1" toModel={toModel} />
      </ToastProvider>
    </StrictMode>,
  )
  return { ...view, toModel, user: userEvent.setup() }
}

const button = (name: string) => screen.getByRole('button', { name })

async function ready() {
  await waitFor(() => expect(button('Download PDF')).toBeEnabled())
}

const frames = () => [...document.querySelectorAll('iframe')]

async function printedFrame() {
  await waitFor(() => expect(frames()).toHaveLength(1))
  const [frame] = frames()
  fireEvent.load(frame)
  return frame
}

describe('PdfActions', () => {
  it('downloads the PDF of the current template using stored document data', async () => {
    const { user, toModel } = setup()
    expect(button('Download PDF')).toBeDisabled()
    await ready()
    await user.click(button('Download PDF'))

    await waitFor(() => expect(clickedLinks).toHaveLength(1))
    expect(toModel).toHaveBeenCalledWith()
    expect(renderPdf).toHaveBeenCalledWith({ config, model }, expect.anything())
    expect(clickedLinks[0]).toEqual({ href: 'blob:pdf-1', download: 'Quotation-Q-1-Acme.pdf' })
    const blob = vi.mocked(URL.createObjectURL).mock.calls[0][0] as Blob
    expect(blob.type).toBe('application/pdf')
    expect(button('Download PDF')).toBeEnabled()
  })

  describe('in the desktop app', () => {
    /** The shell's answer to "save this PDF", given when the test calls it. */
    function shell() {
      let saved: (file: { id: number; path: string } | null) => void = () => {}
      let failed: (message: string) => void = () => {}
      const invoke = vi.fn(
        () =>
          new Promise((resolve, reject) => {
            saved = resolve
            failed = reject
          }),
      )
      window.__TAURI_INTERNALS__ = { invoke: invoke as never }
      return {
        invoke,
        saved: (path: string | null) => saved(path === null ? null : { id: 3, path }),
        failed: (message: string) => failed(message),
      }
    }

    async function download() {
      const { user } = setup()
      await ready()
      await user.dblClick(button('Download PDF'))
      return user
    }

    it('asks the shell once and names the place it saved to', async () => {
      const desktop = shell()
      await download()
      await waitFor(() => expect(desktop.invoke).toHaveBeenCalled())
      expect(button('Download PDF')).toBeDisabled()

      desktop.saved('D:\\Offers\\Quotation-Q-1-Acme.pdf')

      expect(
        await screen.findByText('Saved to D:\\Offers\\Quotation-Q-1-Acme.pdf'),
      ).toBeInTheDocument()
      expect(desktop.invoke).toHaveBeenCalledTimes(1)
      expect(clickedLinks).toHaveLength(0)
      expect(button('Download PDF')).toBeEnabled()
    })

    it.each([
      ['Open', 'open_saved_pdf'],
      ['Show in folder', 'show_saved_pdf'],
    ])('offers "%s", naming the saved file only by its number', async (label, command) => {
      const desktop = shell()
      const user = await download()
      await waitFor(() => expect(desktop.invoke).toHaveBeenCalled())
      desktop.saved('D:\\Offers\\Quotation-Q-1-Acme.pdf')

      await user.click(await screen.findByRole('button', { name: label }))

      expect(desktop.invoke).toHaveBeenLastCalledWith(command, { id: 3 })
    })

    it('says nothing when the user cancels', async () => {
      const desktop = shell()
      await download()
      await waitFor(() => expect(desktop.invoke).toHaveBeenCalled())

      desktop.saved(null)

      await ready()
      expect(screen.getByRole('region', { name: 'Notifications' })).toBeEmptyDOMElement()
    })

    it('shows why the file could not be saved', async () => {
      const desktop = shell()
      await download()
      await waitFor(() => expect(desktop.invoke).toHaveBeenCalled())

      desktop.failed('Could not save Quote.pdf: there is not enough space on the drive.')

      expect(
        await screen.findByText(
          'Could not save Quote.pdf: there is not enough space on the drive.',
        ),
      ).toBeInTheDocument()
      await ready()
    })
  })

  it('says when the template did not load and can retry', async () => {
    vi.mocked(fetchPrintTemplate).mockRejectedValue(new Error('offline'))
    const { user } = setup()
    expect(await screen.findByText('Failed to load the PDF template.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Download PDF' })).toBeNull()

    vi.mocked(fetchPrintTemplate).mockResolvedValue({ data: testResponse(config) } as never)
    await user.click(button('Retry'))
    await ready()
  })

  it('shows a busy button while rendering and reports a failure', async () => {
    let fail: (error: Error) => void = () => {}
    vi.mocked(renderPdf).mockImplementation(
      () => new Promise((_, reject) => (fail = reject)),
    )
    const { user } = setup()
    await ready()
    await user.click(button('Download PDF'))
    await waitFor(() => expect(renderPdf).toHaveBeenCalled())
    expect(button('Download PDF')).toHaveAttribute('aria-busy', 'true')
    expect(button('Print')).toBeDisabled()

    fail(new Error('Out of memory.'))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Failed to create the PDF. Out of memory.',
    )
    expect(button('Download PDF')).toBeEnabled()
  })

  it('aborts the render when the page goes away', async () => {
    let signal: AbortSignal | undefined
    vi.mocked(renderPdf).mockImplementation((_, options) => {
      signal = options?.signal
      return new Promise(() => {})
    })
    const { user, unmount } = setup()
    await ready()
    await user.click(button('Download PDF'))
    await waitFor(() => expect(signal).toBeDefined())
    unmount()
    expect(signal?.aborted).toBe(true)
  })

  it('prints the PDF through a hidden frame and cleans up', async () => {
    const { user, unmount } = setup()
    await ready()
    await user.click(button('Print'))
    const frame = await printedFrame()

    expect(frame.getAttribute('src')).toBe('blob:pdf-1')
    expect(frameWindow.print).toHaveBeenCalled()
    expect(frame.isConnected).toBe(true)
    expect(URL.revokeObjectURL).not.toHaveBeenCalled()
    await ready()

    await user.click(button('Print'))
    await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:pdf-1'))
    expect(frame.isConnected).toBe(false)
    expect(frames()).toHaveLength(1)

    unmount()
    expect(frames()).toHaveLength(0)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:pdf-2')
  })

  it('opens the PDF in a new tab when the browser cannot print the frame', async () => {
    frameWindow.print.mockImplementation(() => {
      throw new Error('blocked')
    })
    const { user } = setup()
    await ready()
    await user.click(button('Print'))
    await printedFrame()

    expect(openWindow).toHaveBeenCalledWith('blob:pdf-1', '_blank')
    expect(await screen.findByText(/opened in a new tab/)).toBeInTheDocument()
    expect(frames()).toHaveLength(0)
  })

  it('offers an Open PDF action when the new tab is blocked too', async () => {
    Object.defineProperty(navigator, 'pdfViewerEnabled', { configurable: true, value: false })
    openWindow.mockReturnValue(null)
    const { user } = setup()
    await ready()
    await user.click(button('Print'))

    const open = await screen.findByRole('button', { name: 'Open PDF' })
    expect(frames()).toHaveLength(0)
    openWindow.mockReturnValue({})
    await user.click(open)
    expect(openWindow).toHaveBeenCalledTimes(2)
  })

  it('previews every page and downloads or prints those same bytes', async () => {
    const { user } = setup()
    await ready()
    await user.click(button('Preview'))

    const dialog = await screen.findByRole('dialog', { name: 'Quote #1' })
    const inDialog = within(dialog)
    expect(await inDialog.findByText('2 pages')).toBeInTheDocument()
    expect(inDialog.getByRole('img', { name: 'Page 2 of 2' })).toBeInTheDocument()
    expect(inDialog.getByRole('region', { name: 'Quote #1 preview' })).toBeInTheDocument()
    const renders = vi.mocked(renderPdf).mock.calls.length

    await user.click(inDialog.getByRole('button', { name: 'Download PDF' }))
    expect(clickedLinks[0].download).toBe('Quotation-Q-1-Acme.pdf')
    await user.click(inDialog.getByRole('button', { name: 'Print' }))
    await printedFrame()
    expect(frameWindow.print).toHaveBeenCalled()
    expect(renderPdf).toHaveBeenCalledTimes(renders)

    await user.click(inDialog.getByRole('button', { name: 'Close preview' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('lets a failed preview be retried', async () => {
    vi.mocked(renderPdf).mockRejectedValue(new Error('Bad font.'))
    const { user } = setup()
    await ready()
    await user.click(button('Preview'))
    const dialog = within(await screen.findByRole('dialog'))
    expect(await dialog.findByRole('alert')).toHaveTextContent('Bad font.')
    expect(dialog.getByRole('button', { name: 'Download PDF' })).toBeDisabled()

    vi.mocked(renderPdf).mockResolvedValue(bytes)
    await user.click(dialog.getByRole('button', { name: 'Retry' }))
    expect(await dialog.findByText('2 pages')).toBeInTheDocument()
  })

  it('does not trigger a duplicate pdf.js draw when ResizeObserver fires before the first draw settles', async () => {
    vi.useFakeTimers()
    try {
      const observers: ResizeObserverCallback[] = []
      class FakeResizeObserver {
        cb: ResizeObserverCallback
        constructor(cb: ResizeObserverCallback) {
          this.cb = cb
          observers.push(cb)
        }
        observe() {
          this.cb([], this as unknown as ResizeObserver)
        }
        disconnect() {}
        unobserve() {}
      }
      vi.stubGlobal('ResizeObserver', FakeResizeObserver)

      const mock = fakePdfjs(1)
      vi.mocked(loadPdfjs).mockResolvedValue(mock as never)

      const { rerender } = render(<PdfPreview data={null} label="Preview" />)
      await vi.advanceTimersByTimeAsync(200)
      rerender(<PdfPreview data={bytes} label="Preview" />)
      await vi.advanceTimersByTimeAsync(200)

      expect(mock.getDocument).toHaveBeenCalledTimes(1)
    } finally {
      vi.useRealTimers()
    }
  })

  it('destroys an in-flight pdf.js task immediately on unmount', async () => {
    const destroy = vi.fn(async () => {})
    vi.mocked(loadPdfjs).mockResolvedValue({
      getDocument: vi.fn(() => ({
        promise: new Promise(() => {}),
        destroy,
      })),
    } as never)

    const { unmount } = render(<PdfPreview data={bytes} label="Preview" />)
    await waitFor(() => expect(loadPdfjs).toHaveBeenCalled())
    unmount()
    await waitFor(() => expect(destroy).toHaveBeenCalledTimes(1))
  })

  it('ignores a late iframe load event after printPdf.dispose()', () => {
    const job = printPdf(bytes)
    const [frame] = frames()
    expect(frame).toBeDefined()
    job.dispose()
    fireEvent.load(frame)
    expect(frameWindow.print).not.toHaveBeenCalled()
    expect(openWindow).not.toHaveBeenCalled()
  })
})
