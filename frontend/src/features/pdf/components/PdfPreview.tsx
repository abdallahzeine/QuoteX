import { useEffect, useRef, useState } from 'react'
import { loadPdfjs, sharedPdfWorker } from '../../../shared/pdfjs'

type PdfPreviewProps = {
  /** The PDF to show; null until the first render finishes. */
  data: Uint8Array | null
  /** Accessible name of the preview. */
  label: string
  /** A newer version is being made; the current pages stay on screen. */
  updating?: boolean
  /** Sizes the scrolling page area. */
  className?: string
}

const FALLBACK_WIDTH = 800
const MAX_PIXEL_RATIO = 3

function releaseCanvases(container: HTMLElement | null) {
  if (!container) return
  for (const canvas of container.querySelectorAll('canvas')) {
    canvas.width = 0
    canvas.height = 0
  }
}

export function PdfPreview({ data, label, updating = false, className = '' }: PdfPreviewProps) {
  const pagesRef = useRef<HTMLDivElement>(null)
  const drawnWidth = useRef(0)
  const [resizes, setResizes] = useState(0)
  const [pageCount, setPageCount] = useState(0)
  const [failed, setFailed] = useState<Uint8Array | null>(null)

  // Redraw when the width changes, so pages stay sharp.
  useEffect(() => {
    const pages = pagesRef.current
    if (!pages || typeof ResizeObserver === 'undefined') return
    let timer = 0
    const observer = new ResizeObserver(() => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => {
        const width = pages.clientWidth
        if (drawnWidth.current && width && Math.abs(width - drawnWidth.current) > 8) {
          setResizes((value) => value + 1)
        }
      }, 150)
    })
    observer.observe(pages)
    return () => {
      window.clearTimeout(timer)
      observer.disconnect()
    }
  }, [])

  useEffect(() => {
    const container = pagesRef.current
    return () => releaseCanvases(container)
  }, [])

  useEffect(() => {
    if (!data) {
      if (pagesRef.current) {
        releaseCanvases(pagesRef.current)
        pagesRef.current.replaceChildren()
      }
      drawnWidth.current = 0
      return
    }
    let cancelled = false
    let destroyed = false
    let cancelPage: (() => void) | null = null
    let destroyTask: (() => Promise<void>) | null = null
    const destroyOnce = () => {
      if (destroyed || !destroyTask) return
      destroyed = true
      void destroyTask().catch(() => {})
    }

    async function draw(bytes: Uint8Array) {
      const pdfjs = await loadPdfjs()
      if (cancelled) return
      // pdf.js moves the buffer to its worker, so hand it a copy: the same
      // bytes are still needed for download and print.
      const width = pagesRef.current?.clientWidth || FALLBACK_WIDTH
      drawnWidth.current = width
      const worker = sharedPdfWorker(pdfjs)
      const task = pdfjs.getDocument(
        worker ? { data: bytes.slice(), worker } : { data: bytes.slice() },
      )
      destroyTask = () => task.destroy()
      if (cancelled) {
        destroyOnce()
        return
      }
      const pdf = await task.promise
      const ratio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO)
      const canvases: HTMLCanvasElement[] = []

      for (let number = 1; number <= pdf.numPages; number += 1) {
        const page = await pdf.getPage(number)
        if (cancelled) {
          for (const c of canvases) {
            c.width = 0
            c.height = 0
          }
          return
        }
        const natural = page.getViewport({ scale: 1 })
        const viewport = page.getViewport({ scale: (width / natural.width) * ratio })
        const canvas = document.createElement('canvas')
        canvas.width = Math.floor(viewport.width)
        canvas.height = Math.floor(viewport.height)
        canvas.className = 'block h-auto w-full bg-white shadow-md'
        canvas.setAttribute('role', 'img')
        canvas.setAttribute('aria-label', `Page ${number} of ${pdf.numPages}`)
        const render = page.render({ canvas, viewport })
        cancelPage = () => render.cancel()
        await render.promise
        canvases.push(canvas)
      }

      if (cancelled || !pagesRef.current) {
        for (const c of canvases) {
          c.width = 0
          c.height = 0
        }
        return
      }
      // Swap all pages at once so the previous version never flickers away.
      releaseCanvases(pagesRef.current)
      pagesRef.current.replaceChildren(...canvases)
      setPageCount(canvases.length)
      setFailed(null)
    }

    draw(data)
      .catch(() => {
        if (!cancelled) setFailed(data)
      })
      .finally(destroyOnce)

    return () => {
      cancelled = true
      cancelPage?.()
      destroyOnce()
    }
  }, [data, resizes])

  const busy = updating || (data !== null && pageCount === 0 && failed !== data)

  return (
    <div className="flex min-h-0 min-w-0 flex-col gap-2">
      <div className="flex min-h-5 items-center justify-between gap-2 text-xs text-quotex-text-muted">
        <span>{pageCount ? `${pageCount} ${pageCount === 1 ? 'page' : 'pages'}` : ''}</span>
        {busy ? (
          <span role="status" className="flex items-center gap-1">
            <span className="loading loading-spinner loading-xs text-primary" aria-hidden />
            Updating preview…
          </span>
        ) : null}
      </div>
      {failed !== null && failed === data ? (
        <p role="alert" className="text-sm text-quotex-error">
          Failed to show the preview. You can still download the PDF.
        </p>
      ) : null}
      <div
        role="region"
        aria-label={label}
        tabIndex={0}
        className={`min-w-0 overflow-auto rounded-lg border border-quotex-border bg-quotex-bg p-3 ${className}`}
        style={{ scrollbarGutter: 'stable' }}
      >
        <div ref={pagesRef} className="flex w-full flex-col gap-3" />
      </div>
    </div>
  )
}
