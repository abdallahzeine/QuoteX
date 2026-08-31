/** Match backend MAX_TOTAL_BYTES — ratios are of this budget. */
export const MAX_UPLOAD_BYTES = 25 * 1024 * 1024

/** Pack a request until this fraction of the upload budget is full. */
const BATCH_FILL_RATIO = 0.8

/** Compress a single file when it alone exceeds this fraction of the budget. */
const COMPRESS_IF_RATIO = 0.12

/** Aim for each output page/file around this fraction of the budget. */
const TARGET_FILE_RATIO = 0.08

/** Soft cap on pages per request (backend MAX_FILES is 10). */
const MAX_FILES_PER_BATCH = 10

const JPEG_QUALITY_MIN = 0.55
const JPEG_QUALITY_MAX = 0.92

function isPdf(file: File): boolean {
  return file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')
}

function isImage(file: File): boolean {
  if (file.type.startsWith('image/')) return true
  return /\.(png|jpe?g|webp)$/i.test(file.name)
}

/** Quality from how far over target we are — ratio, not fixed MB. */
export function qualityForSize(size: number, targetBytes: number): number {
  if (size <= targetBytes) return JPEG_QUALITY_MAX
  const ratio = targetBytes / size
  return Math.min(JPEG_QUALITY_MAX, Math.max(JPEG_QUALITY_MIN, ratio))
}

function canvasToJpegFile(
  canvas: HTMLCanvasElement,
  name: string,
  quality: number,
): Promise<File> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          reject(new Error('Failed to encode JPEG'))
          return
        }
        resolve(new File([blob], name, { type: 'image/jpeg' }))
      },
      'image/jpeg',
      quality,
    )
  })
}

async function loadImageBitmap(file: File): Promise<ImageBitmap> {
  return createImageBitmap(file)
}

async function compressImageFile(file: File, targetBytes: number): Promise<File> {
  if (file.size <= MAX_UPLOAD_BYTES * COMPRESS_IF_RATIO) return file

  const bmp = await loadImageBitmap(file)
  try {
    let scale = 1
    // shrink dimensions if still huge relative to target
    if (file.size > targetBytes * 2) {
      scale = Math.sqrt(targetBytes / file.size)
      scale = Math.min(1, Math.max(0.35, scale))
    }
    const w = Math.max(1, Math.round(bmp.width * scale))
    const h = Math.max(1, Math.round(bmp.height * scale))
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    const ctx = canvas.getContext('2d')
    if (!ctx) return file
    ctx.drawImage(bmp, 0, 0, w, h)

    let quality = qualityForSize(file.size, targetBytes)
    let out = await canvasToJpegFile(
      canvas,
      file.name.replace(/\.[^.]+$/, '') + '.jpg',
      quality,
    )
    // one more pass if still over target
    if (out.size > targetBytes && quality > JPEG_QUALITY_MIN) {
      quality = Math.max(JPEG_QUALITY_MIN, quality * (targetBytes / out.size))
      out = await canvasToJpegFile(
        canvas,
        file.name.replace(/\.[^.]+$/, '') + '.jpg',
        quality,
      )
    }
    return out.size < file.size ? out : file
  } finally {
    bmp.close()
  }
}

let workerReady: Promise<void> | null = null

async function ensurePdfjs() {
  if (!workerReady) {
    workerReady = (async () => {
      const pdfjs = await import('pdfjs-dist')
      pdfjs.GlobalWorkerOptions.workerSrc = new URL(
        'pdfjs-dist/build/pdf.worker.min.mjs',
        import.meta.url,
      ).toString()
    })()
  }
  await workerReady
  return import('pdfjs-dist')
}

async function pdfToJpegPages(file: File, targetBytes: number): Promise<File[]> {
  const pdfjs = await ensurePdfjs()
  const data = new Uint8Array(await file.arrayBuffer())
  const doc = await pdfjs.getDocument({ data }).promise
  const base = file.name.replace(/\.pdf$/i, '') || 'page'
  // budget per page from page count (ratio of target)
  const perPageTarget = Math.max(
    targetBytes / Math.max(doc.numPages, 1),
    MAX_UPLOAD_BYTES * TARGET_FILE_RATIO * 0.25,
  )
  const out: File[] = []

  for (let i = 1; i <= doc.numPages; i++) {
    const page = await doc.getPage(i)
    const unscaled = page.getViewport({ scale: 1 })
    // ~1600px wide max for VLM text; scale is ratio of that, not fixed MB
    const maxEdge = 1600
    const scale = Math.min(2, maxEdge / Math.max(unscaled.width, unscaled.height))
    const viewport = page.getViewport({ scale })
    const canvas = document.createElement('canvas')
    canvas.width = viewport.width
    canvas.height = viewport.height
    const ctx = canvas.getContext('2d')
    if (!ctx) continue
    await page.render({ canvasContext: ctx, viewport, canvas }).promise

    const est = canvas.width * canvas.height * 0.4
    let quality = qualityForSize(est, perPageTarget)
    let jpeg = await canvasToJpegFile(canvas, `${base}-p${i}.jpg`, quality)
    if (jpeg.size > perPageTarget && quality > JPEG_QUALITY_MIN) {
      quality = Math.max(JPEG_QUALITY_MIN, quality * (perPageTarget / jpeg.size))
      jpeg = await canvasToJpegFile(canvas, `${base}-p${i}.jpg`, quality)
    }
    out.push(jpeg)
  }

  return out
}

/** Expand/compress uploads: large PDFs → JPEG pages; large images → JPEG. */
export async function prepareImportFiles(files: File[]): Promise<File[]> {
  const targetBytes = MAX_UPLOAD_BYTES * TARGET_FILE_RATIO
  const prepared: File[] = []

  for (const file of files) {
    if (isPdf(file)) {
      if (file.size > MAX_UPLOAD_BYTES * COMPRESS_IF_RATIO) {
        prepared.push(...(await pdfToJpegPages(file, targetBytes)))
      } else {
        prepared.push(file)
      }
      continue
    }
    if (isImage(file)) {
      prepared.push(await compressImageFile(file, targetBytes))
      continue
    }
    prepared.push(file)
  }

  return prepared
}

/** Batch by fill ratio of upload budget (and file count), not a fixed count of 5. */
export function batchFilesByRatio(files: File[]): File[][] {
  const limit = MAX_UPLOAD_BYTES * BATCH_FILL_RATIO
  const batches: File[][] = []
  let current: File[] = []
  let used = 0

  for (const file of files) {
    const nextUsed = used + file.size
    const wouldExceed =
      current.length > 0 &&
      (nextUsed > limit || current.length >= MAX_FILES_PER_BATCH)

    if (wouldExceed) {
      batches.push(current)
      current = []
      used = 0
    }
    current.push(file)
    used += file.size
  }
  if (current.length) batches.push(current)
  return batches
}
