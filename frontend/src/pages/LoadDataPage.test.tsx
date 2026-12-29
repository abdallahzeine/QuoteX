import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { Link, MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { api } from '../api/client'
import type { DataCounts, DataLoadResult, DataPreview } from '../api/dataImport'
import { ToastProvider } from '../components/ui/ToastProvider'
import LoadDataPage from './LoadDataPage'
import QuotesPage from './QuotesPage'

type Reply = [status: number, data: unknown]

const realAdapter = api.defaults.adapter
const sent: { url: string; form: FormData }[] = []

function serve(handle: (url: string, form: FormData) => Reply | Promise<Reply>) {
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const form = config.data as FormData
    sent.push({ url: config.url!, form })
    const [status, data] = await handle(config.url!, form)
    const response = { data, status, statusText: '', headers: {}, config }
    if (status < 400) return response
    throw new AxiosError('Request failed', 'ERR_BAD_RESPONSE', config, null, response)
  }
}

afterEach(() => {
  cleanup()
  sent.length = 0
  api.defaults.adapter = realAdapter
})

const NONE: DataCounts = {
  quotes: 0,
  delivery_notes: 0,
  products: 0,
  customers: 0,
  companies: 0,
  taxes: 0,
}
const OLD: DataCounts = {
  quotes: 71,
  delivery_notes: 2,
  products: 348,
  customers: 46,
  companies: 3,
  taxes: 1,
}
const LIVE: DataCounts = {
  quotes: 5,
  delivery_notes: 1,
  products: 9,
  customers: 4,
  companies: 2,
  taxes: 0,
}

function preview(changes: Partial<DataPreview> = {}): DataPreview {
  return {
    kind: 'later',
    counts: OLD,
    quote_dates: { first: '2025-01-05T10:00:00+00:00', last: '2026-03-02T10:00:00+00:00' },
    logos: [],
    problems: [],
    live: NONE,
    replaces: false,
    ...changes,
  }
}

function loaded(changes: Partial<DataLoadResult> = {}): DataLoadResult {
  return { kind: 'later', counts: OLD, backup: null, missing_logos: [], ...changes }
}

/** Answer the check with `checked` and the load with `result`. */
function answer(checked: DataPreview, result: Reply = [200, loaded()]) {
  serve((url) => (url === '/api/data-import/preview/' ? [200, checked] : result))
}

function open() {
  render(
    <ToastProvider>
      <MemoryRouter initialEntries={['/settings/load-data/']}>
        <Link to="/elsewhere/">Elsewhere</Link>
        <Routes>
          <Route path="/settings/load-data/" element={<LoadDataPage />} />
          <Route path="/elsewhere/" element={<h1>Elsewhere page</h1>} />
        </Routes>
      </MemoryRouter>
    </ToastProvider>,
  )
  return userEvent.setup()
}

const database = (name = 'db.sqlite3') => new File(['data'], name)
const fileInput = () => screen.getByLabelText('Old database file')
const loadButton = () => screen.getByRole('button', { name: 'Load data' })
const loads = () => sent.filter((request) => request.url === '/api/data-import/')

describe('loading old data', () => {
  it('shows what the file holds, loads it and reports the result', async () => {
    answer(preview(), [200, loaded({ missing_logos: ['Sample Co'] })])
    const user = open()

    await user.upload(fileInput(), database())

    expect(await screen.findByText(/later version of QuoteX/)).toBeInTheDocument()
    const row = screen.getByRole('row', { name: /^Quotes/ })
    expect(within(row).getAllByRole('cell').map((cell) => cell.textContent)).toEqual(['71', '0'])

    await user.click(loadButton())

    const done = await screen.findByRole('heading', { name: 'Your data is loaded' })
    expect(done).toHaveFocus()
    expect(screen.getByText('71 quotes')).toBeInTheDocument()
    expect(screen.getByText('3 companies')).toBeInTheDocument()
    expect(screen.getByText('1 tax profile')).toBeInTheDocument()
    expect(screen.getByText(/no logo yet: Sample Co/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to Quotes' })).toHaveAttribute('href', '/quotes/')
    expect(loads()[0].form.get('replace')).toBeNull()
    expect((loads()[0].form.get('database') as File).name).toBe('db.sqlite3')
  })

  it('asks before replacing data, with the numbers that will be deleted', async () => {
    answer(preview({ live: LIVE, replaces: true }), [200, loaded({ backup: 'db-backup.sqlite3' })])
    const user = open()
    await user.upload(fileInput(), database())

    await user.click(await screen.findByRole('button', { name: 'Load data' }))

    const dialog = screen.getByRole('dialog')
    for (const text of [
      '5 quotes',
      '1 delivery note',
      '9 products',
      '4 customers',
      '2 companies',
      '0 tax profiles',
    ]) {
      expect(within(dialog).getByText(text)).toBeInTheDocument()
    }
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(loads()).toEqual([])

    await user.click(loadButton())
    await user.click(screen.getByRole('button', { name: 'Replace data' }))

    expect(await screen.findByText('db-backup.sqlite3')).toBeInTheDocument()
    expect(loads()[0].form.get('replace')).toBe('true')
  })

  it('asks when data appeared after the check', async () => {
    answer(preview(), [409, { detail: 'Confirm.', code: 'replace_needed', live: LIVE }])
    const user = open()
    await user.upload(fileInput(), database())

    await user.click(await screen.findByRole('button', { name: 'Load data' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('5 quotes')).toBeInTheDocument()
  })

  it('keeps an error on the page and checks again on request', async () => {
    let attempts = 0
    serve(() =>
      ++attempts === 1
        ? [400, { detail: 'This database file is damaged and cannot be read.' }]
        : [200, preview()],
    )
    const user = open()
    await user.upload(fileInput(), database())

    expect(await screen.findByRole('alert')).toHaveTextContent('damaged')
    expect(screen.queryByRole('button', { name: 'Load data' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByRole('button', { name: 'Load data' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('keeps the error of a failed load next to the file summary', async () => {
    answer(preview(), [400, { detail: 'The data could not be loaded.' }])
    const user = open()
    await user.upload(fileInput(), database())

    await user.click(await screen.findByRole('button', { name: 'Load data' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')
    expect(loadButton()).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('offers no load for a file with problems', async () => {
    answer(preview({ problems: ['This file is from a newer version of QuoteX.'] }))
    const user = open()

    await user.upload(fileInput(), database())

    expect(await screen.findByRole('alert')).toHaveTextContent('newer version')
    expect(screen.queryByRole('button', { name: 'Load data' })).not.toBeInTheDocument()
  })

  it('drops a late answer about a file that is no longer chosen', async () => {
    let answerFirst!: (reply: Reply) => void
    serve((_url, form) =>
      (form.get('database') as File).name === 'first.db'
        ? new Promise<Reply>((resolve) => (answerFirst = resolve))
        : [200, preview({ kind: '0.2' })],
    )
    const user = open()

    await user.upload(fileInput(), database('first.db'))
    expect(screen.getByRole('status')).toHaveTextContent('Checking the file')
    await user.upload(fileInput(), database('second.db'))
    await screen.findByText(/data from QuoteX 0\.2/)
    answerFirst([400, { detail: 'The first file is damaged.' }])
    await new Promise((resolve) => setTimeout(resolve))

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByText(/data from QuoteX 0\.2/)).toBeInTheDocument()
    expect(screen.queryByText(/later version of QuoteX/)).not.toBeInTheDocument()
  })

  it('sends the chosen logos and says which are still missing', async () => {
    answer(preview({ logos: ['a.png', 'b.png'] }))
    const user = open()
    await user.upload(fileInput(), database())
    const picker = await screen.findByLabelText('Company logos (optional)')
    expect(picker).toHaveAccessibleDescription(/Select these: a\.png, b\.png/)

    await user.upload(picker, new File(['x'], 'A.PNG', { type: 'image/png' }))
    expect(screen.getByRole('status')).toHaveTextContent('Still not selected: b.png')
    await user.click(loadButton())

    await screen.findByRole('heading', { name: 'Your data is loaded' })
    expect(loads()[0].form.getAll('logos').map((file) => (file as File).name)).toEqual(['A.PNG'])
  })

  it('starts over when another file is chosen', async () => {
    answer(preview())
    const user = open()
    await user.upload(fileInput(), database())
    await user.click(await screen.findByRole('button', { name: 'Load data' }))
    await screen.findByRole('heading', { name: 'Your data is loaded' })

    await user.upload(fileInput(), database('other.db'))

    expect(screen.queryByRole('heading', { name: 'Your data is loaded' })).not.toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Load data' })).toBeInTheDocument()
  })

  it('blocks a second click and asks before leaving while loading', async () => {
    let finish!: (reply: Reply) => void
    serve((url) =>
      url === '/api/data-import/preview/'
        ? [200, preview()]
        : new Promise<Reply>((resolve) => (finish = resolve)),
    )
    const user = open()
    await user.upload(fileInput(), database())
    const button = await screen.findByRole('button', { name: 'Load data' })

    await user.click(button)

    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(fileInput()).toBeDisabled()
    expect(screen.getByRole('status')).toHaveTextContent('Do not close QuoteX')
    await user.click(screen.getByRole('link', { name: 'Elsewhere' }))
    expect(screen.getByRole('dialog')).toHaveTextContent('Data is still loading')
    await user.click(screen.getByRole('button', { name: 'Stay' }))

    finish([200, loaded()])

    await screen.findByRole('heading', { name: 'Your data is loaded' })
    expect(loads()).toHaveLength(1)
    await user.click(screen.getByRole('link', { name: 'Elsewhere' }))
    expect(screen.getByRole('heading', { name: 'Elsewhere page' })).toBeInTheDocument()
  })
})

describe('the link to old data on the quotes page', () => {
  const NAME = 'Have data from an older QuoteX? Load it'

  function openQuotes(search: string, count: number) {
    api.defaults.adapter = async (config) => {
      const data = config.url?.startsWith('/api/quotes/')
        ? { count, page: 1, num_pages: 1, results: [] }
        : { count: 0, results: [] }
      return { data, status: 200, statusText: '', headers: {}, config }
    }
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={[`/quotes/${search}`]}>
          <QuotesPage />
        </MemoryRouter>
      </ToastProvider>,
    )
  }

  it('is shown when there are no quotes at all', async () => {
    openQuotes('', 0)

    expect(await screen.findByRole('link', { name: NAME })).toHaveAttribute(
      'href',
      '/settings/load-data/',
    )
  })

  it('is not shown when a filter finds nothing', async () => {
    openQuotes('?date_from=2026-01-01', 0)

    await waitFor(() => expect(screen.getByText(/match the current filters/)).toBeInTheDocument())
    expect(screen.queryByRole('link', { name: NAME })).not.toBeInTheDocument()
  })
})
