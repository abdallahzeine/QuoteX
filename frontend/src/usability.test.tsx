import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { api } from './api/client'
import { SessionContext } from './auth/session'
import { RequireAuth, SessionProvider } from './auth/SessionProvider'
import { ConfirmDialog } from './components/ui/ConfirmDialog'
import { ToastProvider, useToast } from './components/ui/ToastProvider'
import CustomerFilterPicker from './features/customers/components/CustomerFilterPicker'
import { CustomerFormDialog } from './features/customers/components/CustomerFormDialog'
import LoginPage from './pages/LoginPage'
import ProductsPage from './pages/ProductsPage'
import QuotesPage from './pages/QuotesPage'
import TaxesPage from './pages/TaxesPage'
import { apiErrorMessage } from './shared/apiError'
import { listPath, useListParams } from './shared/listParams'

type Reply = [status: number, data: unknown] | 'unreachable'

const realAdapter = api.defaults.adapter
let requests: InternalAxiosRequestConfig[] = []

/** Answers every API call from `handle`, through the real client. */
function serve(handle: (request: InternalAxiosRequestConfig) => Reply) {
  api.defaults.adapter = async (config) => {
    requests.push(config)
    const reply = handle(config)
    if (reply === 'unreachable') throw new AxiosError('Network Error', 'ERR_NETWORK', config)
    const [status, data] = reply
    const response = { data, status, statusText: '', headers: {}, config }
    if (status < 400) return response
    throw new AxiosError('Request failed', 'ERR_BAD_RESPONSE', config, null, response)
  }
}

async function failure(status: number, data: unknown) {
  serve(() => [status, data])
  return api.get('/api/anything/').catch((err: unknown) => err)
}

beforeEach(() => {
  requests = []
  sessionStorage.clear()
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  api.defaults.adapter = realAdapter
})

describe('error messages', () => {
  it('never shows an HTML page or a traceback', async () => {
    for (const body of ['<!doctype html><h1>Server Error</h1>', 'Traceback (most recent call last)']) {
      expect(apiErrorMessage(await failure(500, body), 'Could not save.')).toBe('Could not save.')
    }
  })

  it('names fields in words', async () => {
    const err = await failure(400, {
      phone: ['Too long.'],
      add_no: ['Required.'],
      __all__: ['Already exists.'],
    })
    expect(apiErrorMessage(err, 'x')).toBe('Phone: Too long. Add No: Required. Already exists.')
  })

  it('says when the app cannot be reached', async () => {
    serve(() => 'unreachable')
    const err = await api.get('/api/anything/').catch((e: unknown) => e)
    expect(apiErrorMessage(err, 'x')).toMatch(/can't reach quotex/i)
  })

  it('sends the time zone of this PC', async () => {
    serve(() => [200, {}])
    await api.get('/api/anything/')
    expect(requests[0].headers['X-Time-Zone']).toBe(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    )
  })
})

function Raise({ children }: { children?: React.ReactNode }) {
  const toast = useToast()
  return (
    <>
      <button type="button" onClick={() => toast.success('Saved.')}>
        succeed
      </button>
      <button type="button" onClick={() => toast.error('It failed.')}>
        fail
      </button>
      {children}
    </>
  )
}

const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms))

describe('toasts', () => {
  it('closes errors by itself, later than successes', () => {
    vi.useFakeTimers()
    render(<Raise />, { wrapper: ToastProvider })
    fireEvent.click(screen.getByText('succeed'))
    fireEvent.click(screen.getByText('fail'))

    // Past its time, then past the closing animation.
    wait(5000)
    wait(500)
    expect(screen.queryByText('Saved.')).not.toBeInTheDocument()
    expect(screen.getByText('It failed.')).toBeInTheDocument()

    wait(6000)
    wait(500)
    expect(screen.queryByText('It failed.')).not.toBeInTheDocument()
  })

  it('waits while hovered or focused, and closes by hand', () => {
    vi.useFakeTimers()
    render(<Raise />, { wrapper: ToastProvider })
    fireEvent.click(screen.getByText('fail'))

    fireEvent.mouseEnter(screen.getByRole('alert'))
    wait(30000)
    expect(screen.getByText('It failed.')).toBeInTheDocument()

    fireEvent.mouseLeave(screen.getByRole('alert'))
    fireEvent.focus(screen.getByRole('button', { name: 'Dismiss notification' }))
    wait(30000)
    expect(screen.getByText('It failed.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss notification' }))
    wait(500)
    expect(screen.queryByText('It failed.')).not.toBeInTheDocument()
  })

  it('appears inside an open dialog, where it can be seen', async () => {
    render(
      <ToastProvider>
        <Raise>
          <ConfirmDialog open title="Delete?" onConfirm={() => {}} onCancel={() => {}}>
            Sure?
          </ConfirmDialog>
        </Raise>
      </ToastProvider>,
    )
    fireEvent.click(screen.getByText('fail'))
    await waitFor(() =>
      expect(within(screen.getByRole('dialog')).getByText('It failed.')).toBeInTheDocument(),
    )
  })
})

describe('dialogs', () => {
  it('show their own errors', () => {
    render(
      <ConfirmDialog open title="Delete?" error="It is used on a quote." onConfirm={() => {}} onCancel={() => {}}>
        Sure?
      </ConfirmDialog>,
    )
    expect(within(screen.getByRole('dialog')).getByRole('alert')).toHaveTextContent(
      'It is used on a quote.',
    )
  })

  it('put a form error next to its field and name it at the top', () => {
    render(
      <CustomerFormDialog
        open
        onClose={() => {}}
        name="Acme"
        phone="1"
        onNameChange={() => {}}
        onPhoneChange={() => {}}
        formErrors={{ phone: ['Too long.'] }}
        saving={false}
        onSubmit={() => {}}
      />,
    )
    const dialog = within(screen.getByRole('dialog'))
    expect(dialog.getByText('Please correct: Phone Number.')).toBeInTheDocument()
    expect(dialog.getByText('Too long.')).toBeInTheDocument()
    expect(dialog.queryByText(/phone:/i)).not.toBeInTheDocument()
    expect(dialog.getByLabelText(/phone number/i)).toHaveAttribute('maxlength', '30')
  })

  it('ignore Escape only while busy', () => {
    const dialog = (busy: boolean) => (
      <ConfirmDialog open busy={busy} title="Delete?" onConfirm={() => {}} onCancel={() => {}}>
        Sure?
      </ConfirmDialog>
    )
    const { rerender } = render(dialog(true))
    // fireEvent returns false when the default action was prevented.
    expect(fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' })).toBe(false)
    rerender(dialog(false))
    expect(fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' })).toBe(true)
  })
})

/** A signed-in page: makes an API call, and shows where it is. */
function Work() {
  const toast = useToast()
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  const call = () =>
    api
      .post('/api/work/', {})
      .catch((err: unknown) => toast.error(apiErrorMessage(err, 'Work failed.')))
  return (
    <>
      <output>{pathname + search}</output>
      <button type="button" onClick={() => void call()}>
        work
      </button>
      <button type="button" onClick={() => navigate('/quotes/?page=3')}>
        page three
      </button>
    </>
  )
}

function openApp(path: string) {
  render(
    <ToastProvider>
      <MemoryRouter initialEntries={[path]}>
        <SessionProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<RequireAuth />}>
              <Route path="*" element={<Work />} />
            </Route>
          </Routes>
        </SessionProvider>
      </MemoryRouter>
    </ToastProvider>,
  )
}

const SIGNED_OUT: Reply = [403, { detail: 'No credentials.', code: 'not_authenticated' }]
const USER = { id: 1, username: 'clerk' }

describe('sessions', () => {
  it('goes to sign-in when the session ends, then back to the same place', async () => {
    let signedIn = true
    serve(({ url }) => {
      if (url === '/api/auth/login/') {
        signedIn = true
        return [200, USER]
      }
      return signedIn ? [200, USER] : SIGNED_OUT
    })
    const user = userEvent.setup()
    openApp('/')
    await user.click(await screen.findByText('page three'))
    signedIn = false
    await user.click(screen.getByText('work'))

    expect(await screen.findByText(/your session has ended/i)).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(requests.map((r) => r.url)).toEqual(['/api/auth/me/', '/api/work/', '/api/auth/me/'])

    await user.type(screen.getByLabelText(/username/i), 'clerk')
    await user.type(screen.getByLabelText(/password/i), 'secret123')
    await user.click(screen.getByRole('button', { name: 'Sign In' }))

    expect(await screen.findByText('work')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('/quotes/?page=3')
  })

  it('stays signed in after a CSRF or permission refusal', async () => {
    serve(({ url }) =>
      url === '/api/auth/me/' ? [200, USER] : [403, { detail: 'CSRF Failed.' }],
    )
    openApp('/')
    await userEvent.click(await screen.findByText('work'))
    expect(await screen.findByRole('alert')).toHaveTextContent('CSRF Failed.')
    expect(screen.getByText('work')).toBeInTheDocument()
  })

  it('does not treat a failed sign-in as an ended session', async () => {
    serve(({ url }) =>
      url === '/api/auth/login/' ? [400, { detail: 'Invalid credentials.' }] : SIGNED_OUT,
    )
    openApp('/')
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText(/username/i), 'clerk')
    await user.type(screen.getByLabelText(/password/i), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Sign In' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid credentials.')
    expect(screen.queryByText(/your session has ended/i)).not.toBeInTheDocument()
  })

  it.each(['/', '/login'])('offers Retry at %s when the app is not running', async (path) => {
    let running = false
    serve(() => (running ? SIGNED_OUT : 'unreachable'))
    openApp(path)
    expect(await screen.findByRole('alert')).toHaveTextContent(/can't reach quotex/i)

    running = true
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('button', { name: 'Sign In' })).toBeInTheDocument()
  })
})

describe('a wrong address', () => {
  it('shows Page not found with a way back', async () => {
    const session = {
      user: null,
      status: 'authenticated' as const,
      expired: false,
      retry: vi.fn(),
      login: vi.fn(),
      setup: vi.fn(),
      logout: vi.fn(),
    }
    render(
      <ToastProvider>
        <SessionContext value={session}>
          <MemoryRouter initialEntries={['/nothing/here']}>
            <App />
          </MemoryRouter>
        </SessionContext>
      </ToastProvider>,
    )
    expect(await screen.findByText('Page not found')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to Quotes' })).toHaveAttribute('href', '/quotes/')
  })
})

const page = (count: number, results: unknown[], extra: object = {}) => ({
  results,
  count,
  page: 1,
  num_pages: Math.ceil(count / 10),
  has_next: count > 10,
  has_previous: false,
  start_index: 1,
  end_index: results.length,
  ...extra,
})

function renderPage(element: React.ReactNode, path: string) {
  render(
    <ToastProvider>
      <MemoryRouter initialEntries={[path]}>{element}</MemoryRouter>
    </ToastProvider>,
  )
}

describe('lists', () => {
  it('keeps page and filters in the address and remembers them for back links', () => {
    function List() {
      const { get, page, update } = useListParams()
      return (
        <>
          <output>{`${get('search')}|${page}`}</output>
          <button type="button" onClick={() => update({ page: 3 })}>
            next
          </button>
          <button type="button" onClick={() => update({ search: 'pump' })}>
            search
          </button>
        </>
      )
    }
    renderPage(<List />, '/products/')
    expect(screen.getByRole('status')).toHaveTextContent('|1')

    fireEvent.click(screen.getByText('next'))
    expect(screen.getByRole('status')).toHaveTextContent('|3')

    // A new search starts again from the first page.
    fireEvent.click(screen.getByText('search'))
    expect(screen.getByRole('status')).toHaveTextContent('pump|1')
  })

  it('shows the real total of quotes and filters by the chosen customer id', async () => {
    const quote = {
      id: 7,
      status: 'active',
      customer: { id: 2, name: 'Ali', phone: '' },
      quote_date: '2026-03-10T10:00:00Z',
      total: '10.00',
      delivery_notes: [],
    }
    serve(() => [200, page(71, [quote], { customer: 'Ali', customer_id: '2' })])
    renderPage(<QuotesPage />, '/quotes/?customer_id=2&customer=Ali&page=2')

    expect(await screen.findByText('71 Quotes')).toBeInTheDocument()
    expect(requests[0].params).toMatchObject({ customer_id: '2', page: 2 })
    expect(listPath('/quotes/')).toBe('/quotes/?customer_id=2&customer=Ali&page=2')
  })

  it('says that select-all covers only this page', async () => {
    const product = {
      id: 1,
      name: 'Valve',
      description: '',
      manfacturer: '',
      model_number: '',
      cost_price: '1',
      selling_price: '2',
    }
    serve(() => [200, page(71, [product])])
    renderPage(<ProductsPage />, '/products/?page=2')

    expect(await screen.findByText('71 Products')).toBeInTheDocument()
    expect(screen.getByLabelText('Select all on this page (1)')).toBeInTheDocument()
    expect(requests[0].params).toMatchObject({ page: 2 })
  })
})

describe('tax rates', () => {
  it('open as a percentage and are saved as typed', async () => {
    const tax = { id: 3, name: 'VAT', percentage: 7.25, description: '', is_active: true, created_at: '2026-01-01T00:00:00Z' }
    serve((request) =>
      request.method === 'get'
        ? [200, { results: [tax], count: 1, page: 1, num_pages: 1, has_next: false, has_previous: false, start_index: 1, end_index: 1 }]
        : [200, tax],
    )
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <MemoryRouter>
          <TaxesPage />
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByText('7.25%')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Edit' }))
    const rate = screen.getAllByLabelText(/tax rate \(%\)/i).find((el) => (el as HTMLInputElement).value === '7.25')!
    await user.clear(rate)
    await user.type(rate, '14.5')
    await user.click(screen.getByRole('button', { name: 'Update Tax Profile' }))

    await waitFor(() => expect(requests.some((r) => r.method === 'put')).toBe(true))
    expect(JSON.parse(requests.find((r) => r.method === 'put')!.data as string)).toMatchObject({
      percentage: '14.5',
    })
  })
})

describe('the customer picker', () => {
  it('works by keyboard alone and says when there are more results', async () => {
    const ali = { id: 2, name: 'Ali', phone: '' }
    serve(() => [200, { results: [ali], total: 80 }])
    const onChange = vi.fn()
    render(<CustomerFilterPicker value="" onChange={onChange} />)
    const user = userEvent.setup()

    await user.tab()
    expect(screen.getByRole('button', { name: 'Filter by customer' })).toHaveFocus()
    await user.keyboard('{Enter}')
    const result = await screen.findByRole('button', { name: 'Ali' })
    expect(screen.getByText('Showing the first 1 of 80. Type to narrow down.')).toBeInTheDocument()

    result.focus()
    await user.keyboard('{Enter}')
    expect(onChange).toHaveBeenCalledWith(ali)
  })
})
