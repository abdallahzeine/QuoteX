/** Longest side of a logo placed in a PDF, in pixels: sharp in print, small in the file. */
const MAX_SIDE = 900
const MAX_CACHED_LOGOS = 16

const logoCache = new Map<string, Uint8Array>()

function cacheLogo(url: string, bytes: Uint8Array) {
  if (logoCache.size >= MAX_CACHED_LOGOS && !logoCache.has(url)) {
    const oldest = logoCache.keys().next().value
    if (oldest !== undefined) logoCache.delete(oldest)
  }
  logoCache.set(url, bytes)
}

/**
 * The logo as a PNG the engine can read: GIF, WebP, BMP and rotated JPEG
 * uploads all become one, and large photos are scaled down. Cached by URL on
 * success so repeated renders do not re-fetch or re-encode it. Null when there
 * is no logo or it cannot be loaded; a document is made without it then.
 */
export async function loadLogo(url: string, signal?: AbortSignal): Promise<Uint8Array | null> {
  if (signal?.aborted) throw new DOMException('The PDF was cancelled.', 'AbortError')
  const cached = logoCache.get(url)
  if (cached) return cached

  try {
    const response = await fetch(url, { credentials: 'same-origin', signal })
    if (!response.ok) return null
    const image = await createImageBitmap(await response.blob())
    const canvas = document.createElement('canvas')
    try {
      const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
      canvas.width = Math.max(1, Math.round(image.width * scale))
      canvas.height = Math.max(1, Math.round(image.height * scale))
      canvas.getContext('2d')?.drawImage(image, 0, 0, canvas.width, canvas.height)
      const png = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
      if (!png) return null
      const bytes = new Uint8Array(await png.arrayBuffer())
      cacheLogo(url, bytes)
      return bytes
    } finally {
      image.close()
      canvas.width = 0
      canvas.height = 0
    }
  } catch (error) {
    if (signal?.aborted) throw error
    return null
  }
}
