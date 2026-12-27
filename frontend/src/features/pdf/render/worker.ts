import init from 'takumi-pdf/no-init'
import wasmUrl from 'takumi-pdf/takumi_pdf_wasm_bg.wasm?url'
import { FONT_URLS } from './fontUrls'
import { createRequestHandler, type WorkerRequest, type WorkerResponse } from './protocol'
import { renderDocument } from './renderDocument'

// The project compiles against the DOM types, which describe a window.
const scope = self as unknown as {
  postMessage: (message: WorkerResponse, transfer: Transferable[]) => void
  onmessage: (event: MessageEvent<WorkerRequest>) => void
}

let engine: Promise<unknown> | null = null
const fontBytes = new Map<string, Promise<Uint8Array>>()

function startEngine() {
  engine ??= init({ module_or_path: wasmUrl }).catch((error: unknown) => {
    engine = null
    throw error
  })
  return engine
}

function loadFont(file: string) {
  let pending = fontBytes.get(file)
  if (!pending) {
    pending = fetch(FONT_URLS[file])
      .then((response) => {
        if (!response.ok) throw new Error(`Font ${file} did not load (${response.status}).`)
        return response.arrayBuffer()
      })
      .then((buffer) => new Uint8Array(buffer))
      .catch((error: unknown) => {
        fontBytes.delete(file)
        throw error
      })
    fontBytes.set(file, pending)
  }
  return pending
}

const handle = createRequestHandler(
  async (input, logo, signal) => {
    await startEngine()
    return renderDocument(input, { loadFont, logo, signal })
  },
  (response, transfer) => scope.postMessage(response, transfer),
)

scope.onmessage = (event) => {
  void handle(event.data)
}
