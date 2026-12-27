// The messages between client.ts and worker.ts.
import type { PdfRenderInput } from '../types'

export type WorkerRequest =
  | { type: 'render'; id: number; input: PdfRenderInput; logo: Uint8Array | null }
  | { type: 'abort'; id: number }

export type WorkerResponse =
  | { id: number; ok: true; bytes: Uint8Array<ArrayBuffer> }
  | { id: number; ok: false; error: { name: string; message: string } }

type Render = (
  input: PdfRenderInput,
  logo: Uint8Array | null,
  signal: AbortSignal,
) => Promise<Uint8Array<ArrayBuffer>>

type Post = (response: WorkerResponse, transfer: ArrayBuffer[]) => void

/** The worker's side: one reply for every render request, errors included. */
export function createRequestHandler(render: Render, post: Post) {
  const running = new Map<number, AbortController>()

  return async (request: WorkerRequest) => {
    if (request.type === 'abort') {
      running.get(request.id)?.abort()
      return
    }
    const { id, input, logo } = request
    const controller = new AbortController()
    running.set(id, controller)
    try {
      const bytes = await render(input, logo, controller.signal)
      post({ id, ok: true, bytes }, [bytes.buffer])
    } catch (cause) {
      const error = cause instanceof Error ? cause : new Error(String(cause))
      post({ id, ok: false, error: { name: error.name, message: error.message } }, [])
    } finally {
      running.delete(id)
    }
  }
}
