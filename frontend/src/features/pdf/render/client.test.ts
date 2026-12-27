import { describe, expect, it, vi } from 'vitest'
import { factoryConfig } from '../testing'
import { sampleModelFor } from '../samples'
import type { PdfRenderInput } from '../types'
import { createPdfClient } from './client'
import { createRequestHandler, type WorkerRequest, type WorkerResponse } from './protocol'

class FakeWorker {
  sent: WorkerRequest[] = []
  terminated = false
  onmessage: ((event: MessageEvent<WorkerResponse>) => void) | null = null
  onerror: ((event: ErrorEvent) => void) | null = null
  onmessageerror: ((event: MessageEvent) => void) | null = null
  postMessage = (message: WorkerRequest) => void this.sent.push(message)
  terminate = () => void (this.terminated = true)
  reply(data: WorkerResponse) {
    this.onmessage?.({ data } as MessageEvent<WorkerResponse>)
  }
  renders() {
    return this.sent.flatMap((message) => (message.type === 'render' ? [message] : []))
  }
}

function setup(loadLogo = vi.fn(async (): Promise<Uint8Array | null> => null)) {
  const workers: FakeWorker[] = []
  const render = createPdfClient({
    createWorker: () => {
      workers.push(new FakeWorker())
      return workers[workers.length - 1]
    },
    loadLogo,
  })
  return { render, workers, loadLogo }
}

const input = (logoUrl: string | null = null): PdfRenderInput => ({
  config: factoryConfig('quote'),
  model: { ...sampleModelFor('quote'), company: { ...sampleModelFor('quote').company, logoUrl } },
})

const bytes = (value: number) => new Uint8Array([value])
const sent = (worker: () => FakeWorker | undefined, count: number) =>
  vi.waitFor(() => expect(worker()?.renders()).toHaveLength(count))

describe('render client', () => {
  it('starts one worker, only when a PDF is first asked for', async () => {
    const { render, workers } = setup()
    expect(workers).toHaveLength(0)
    void render(input())
    void render(input())
    await sent(() => workers[0], 2)
    expect(workers).toHaveLength(1)
  })

  it('gives each request its own reply, in any order', async () => {
    const { render, workers } = setup()
    const first = render(input())
    const second = render(input())
    await sent(() => workers[0], 2)
    const [a, b] = workers[0].renders()
    workers[0].reply({ id: b.id, ok: true, bytes: bytes(2) })
    workers[0].reply({ id: a.id, ok: true, bytes: bytes(1) })
    expect(await first).toEqual(bytes(1))
    expect(await second).toEqual(bytes(2))
  })

  it('passes the worker error back', async () => {
    const { render, workers } = setup()
    const result = render(input())
    await sent(() => workers[0], 1)
    workers[0].reply({ id: workers[0].renders()[0].id, ok: false, error: { name: 'RangeError', message: 'bad' } })
    await expect(result).rejects.toMatchObject({ name: 'RangeError', message: 'bad' })
  })

  it('rejects with an AbortError and tells the worker', async () => {
    const { render, workers } = setup()
    const controller = new AbortController()
    const result = render(input(), { signal: controller.signal })
    await sent(() => workers[0], 1)
    controller.abort()
    await expect(result).rejects.toMatchObject({ name: 'AbortError' })
    const { id } = workers[0].renders()[0]
    expect(workers[0].sent).toContainEqual({ type: 'abort', id })
    workers[0].reply({ id, ok: true, bytes: bytes(1) })
  })

  it('does not start a worker for an already aborted request', async () => {
    const { render, workers } = setup()
    await expect(render(input(), { signal: AbortSignal.abort() })).rejects.toMatchObject({
      name: 'AbortError',
    })
    expect(workers).toHaveLength(0)
  })

  it('fails what was in flight after a crash and starts a new worker', async () => {
    const { render, workers } = setup()
    const lost = render(input())
    await sent(() => workers[0], 1)
    workers[0].onerror?.({ message: 'out of memory' } as ErrorEvent)
    await expect(lost).rejects.toThrow('out of memory')
    expect(workers[0].terminated).toBe(true)

    const next = render(input())
    await sent(() => workers[1], 1)
    workers[1].reply({ id: workers[1].renders()[0].id, ok: true, bytes: bytes(3) })
    expect(await next).toEqual(bytes(3))
  })

  it('loads the logo only when the document prints it', async () => {
    const loadLogo = vi.fn(async (): Promise<Uint8Array | null> => bytes(9))
    const { render, workers } = setup(loadLogo)
    void render(input('/media/logo.gif'))
    await sent(() => workers[0], 1)
    expect(workers[0].renders()[0].logo).toEqual(bytes(9))

    const hidden = input('/media/logo.gif')
    hidden.config.fields['company.logo'].visible = false
    void render(hidden)
    await sent(() => workers[0], 2)
    expect(loadLogo).toHaveBeenCalledTimes(1)
  })

  it('goes on without a logo that fails to load', async () => {
    const { render, workers } = setup(vi.fn(async () => Promise.reject(new Error('404'))))
    void render(input('/media/logo.gif'))
    await sent(() => workers[0], 1)
    expect(workers[0].renders()[0].logo).toBeNull()
  })
})

describe('worker request handler', () => {
  it('posts the bytes, or the error, under the request id', async () => {
    const posted: WorkerResponse[] = []
    const handle = createRequestHandler(
      async (_input, logo) => {
        if (logo) throw new TypeError('broken')
        return bytes(1)
      },
      (response) => posted.push(response),
    )
    await handle({ type: 'render', id: 1, input: input(), logo: null })
    await handle({ type: 'render', id: 2, input: input(), logo: bytes(0) })
    expect(posted).toEqual([
      { id: 1, ok: true, bytes: bytes(1) },
      { id: 2, ok: false, error: { name: 'TypeError', message: 'broken' } },
    ])
  })

  it('aborts the render it is told to', async () => {
    let seen: AbortSignal | undefined
    let finish = () => {}
    const handle = createRequestHandler(
      (_input, _logo, signal) => {
        seen = signal
        return new Promise((resolve) => (finish = () => resolve(bytes(1))))
      },
      () => {},
    )
    const running = handle({ type: 'render', id: 7, input: input(), logo: null })
    await handle({ type: 'abort', id: 7 })
    expect(seen?.aborted).toBe(true)
    finish()
    await running
  })
})
