import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getCustomerProfile } from '../../api/customers'
import { createProduct } from '../../api/products'
import {
  deliverDeliveryNote,
  fetchDeliveryNote,
  fetchDeliveryNotes,
} from '../../api/deliveryNotes'
import { fetchPrintTemplate } from '../../api/printTemplates'
import {
  createQuote,
  fetchQuote,
  fetchQuoteCopy,
  fetchQuoteFormOptions,
  fetchQuotes,
  searchQuoteCustomers,
  searchQuoteProducts,
  updateQuote,
  type QuoteDetail,
  type QuoteFormOptions,
} from '../../api/quotes'
import { ToastProvider } from '../../components/ui/ToastProvider'
import CustomerDetailPage from '../../pages/CustomerDetailPage'
import DeliveryNoteDetailPage from '../../pages/DeliveryNoteDetailPage'
import DeliveryNotesPage from '../../pages/DeliveryNotesPage'
import QuoteDetailPage from '../../pages/QuoteDetailPage'
import QuoteFormPage from '../../pages/QuoteFormPage'
import QuotesPage from '../../pages/QuotesPage'
import { quoteToPdfModel } from '../pdf/adapters'
import { formatDate as formatPdfDate } from '../pdf/document/format'
import ProductSelectModal from './components/ProductSelectModal'
import { QuoteDetailItems } from './components/QuoteDetailItems'
import { QuoteProfitSummary } from './components/QuoteProfitSummary'
import { QuoteTable } from './components/QuoteTable'
import { testConfig, testResponse } from '../pdf/components/testSupport'

vi.mock('../../api/quotes', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/quotes')>()),
  fetchQuote: vi.fn(),
  fetchQuoteCopy: vi.fn(),
  fetchQuoteFormOptions: vi.fn(),
  fetchQuotes: vi.fn(),
  searchQuoteCustomers: vi.fn(),
  searchQuoteProducts: vi.fn(),
  createQuote: vi.fn(),
  updateQuote: vi.fn(),
  acceptQuote: vi.fn(),
  unacceptQuote: vi.fn(),
}))
vi.mock('../../api/deliveryNotes', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/deliveryNotes')>()),
  fetchDeliveryNote: vi.fn(),
  fetchDeliveryNotes: vi.fn(),
  convertQuoteToDeliveryNote: vi.fn(),
  deliverDeliveryNote: vi.fn(),
  undeliverDeliveryNote: vi.fn(),
  revertDeliveryNote: vi.fn(),
}))
vi.mock('../../api/products', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/products')>()),
  createProduct: vi.fn(),
}))
vi.mock('../../api/customers', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/customers')>()),
  getCustomerProfile: vi.fn(),
}))
vi.mock('../../api/printTemplates', () => ({
  fetchPrintTemplate: vi.fn(),
}))

const sampleOptions: QuoteFormOptions = {
  defaults: { company_profile: null, tax_profile: null },
  customers: [
    { id: 1, name: 'Orion Corp', phone: '555-0100' },
    { id: 2, name: 'Beta Labs', phone: '555-0200' },
  ],
  companies: [{ id: 10, name: 'Northstar', city: 'Metropolis' }],
  tax_profiles: [{ id: 5, name: 'VAT', percentage: 16 }],
  manufacturers: ['Vortex'],
}

const sampleQuote = {
  id: 42,
  status: 'active',
  delivery_notes: [],
  customer: { id: 1, name: 'Orion Corp', phone: '555-0100' },
  company: {
    id: 10,
    name: 'Northstar',
    email: 'sales@northstar.example',
    phone: '555-0100',
    tax_code: 'TX-1',
    commercial_registration: 'CR-1',
    terms: 'Net 15',
    street: 'Main St',
    building: '12',
    area: 'Central',
    post_code: '10001',
    add_no: '4',
    country: 'Wonderland',
    city: 'Metropolis',
    short_address: 'NS1',
    website: 'https://northstar.example',
    full_address: '12, Main St, Central, Metropolis, 10001, Wonderland',
    logo: null,
  },
  tax_profile: { id: 5, name: 'VAT', rate: '0.1500', percentage: 15 },
  tax_rate: '0.1500',
  effective_tax_rate: '0.1500',
  effective_tax_rate_percentage: 15,
  tax_display_name: 'VAT',
  quote_date: '2026-04-01T10:00:00Z',
  created_at: '2026-04-01T10:00:00Z',
  updated_at: '2026-04-02T12:00:00Z',
  items: [
    {
      id: 1,
      product: {
        id: 7,
        name: 'Precision Valve',
        description: 'Brass body, 25 mm ports.\nSpring return.',
        model_number: 'PV-1',
        manfacturer: 'Vortex',
        cost_price: '120.00',
        selling_price: '100.00',
        price: '100.00',
      },
      unit_price: '100.00',
      cost_price: '120.00',
      quantity: 1,
      total_price: '100.00',
      item_cost_total: '120.00',
      item_profit: '-20.00',
      item_profit_margin: -16.67,
    },
  ],
  subtotal: '100.00',
  tax_amount: '15.00',
  total: '115.00',
  total_cost: '120.00',
  total_profit: '-20.00',
  profit_margin_percentage: -16.67,
} as unknown as QuoteDetail

beforeEach(() => {
  vi.mocked(fetchQuoteFormOptions).mockResolvedValue({ data: sampleOptions } as never)
  vi.mocked(fetchPrintTemplate).mockImplementation(
    async (type) => ({ data: testResponse(testConfig(type)) }) as never,
  )
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('Quote detail & profit loss presentation (D, E, H)', () => {
  it('shows losses in error colour with a minus sign', () => {
    render(
      <>
        <QuoteProfitSummary quote={sampleQuote} />
        <QuoteDetailItems quote={sampleQuote} />
      </>,
    )

    const minusAmounts = screen.getAllByText('-SAR 20.00')
    expect(minusAmounts.length).toBeGreaterThanOrEqual(2)
    for (const el of minusAmounts) {
      expect(el.className).toContain('text-quotex-error')
      expect(el.className).not.toContain('text-quotex-success')
    }
    expect(screen.queryByText('$-20.00')).toBeNull()
  })

  it('removes hard-coded 30 days note and locks edit + hides convert when quote has a delivery note', async () => {
    const lockedQuote: QuoteDetail = {
      ...sampleQuote,
      delivery_notes: [{ id: 9, delivery_number: 'DN-2026-0001', status: 'pending' }],
    }
    vi.mocked(fetchQuote).mockResolvedValue({ data: lockedQuote } as never)

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/']}>
          <Routes>
            <Route path="/quotes/:id/" element={<QuoteDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByText('Quote #42')).toBeInTheDocument()
    expect(screen.queryByText(/valid for 30 days/i)).toBeNull()
    expect(screen.queryByRole('button', { name: /convert to delivery note/i })).toBeNull()
    expect(screen.getByRole('link', { name: /DN-2026-0001/ })).toHaveAttribute(
      'href',
      '/delivery-notes/9/',
    )
    expect(screen.queryByRole('link', { name: /edit quote/i })).toBeNull()
    expect(screen.getByText(/locked/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /mark as accepted/i })).toBeEnabled()
  })
})

describe('Delivery note detail delete restriction (E)', () => {
  it('disables Delete Delivery Note when delivered and explains why', async () => {
    vi.mocked(fetchDeliveryNote).mockResolvedValue({
      data: {
        id: 9,
        delivery_number: 'DN-2026-0001',
        quote: { id: 42 },
        customer: { id: 1, name: 'Orion Corp', phone: '555-0100' },
        company: sampleQuote.company,
        status: 'delivered',
        delivery_date: '2026-04-03T10:00:00Z',
        received_by: 'Sam',
        created_at: '2026-04-02T10:00:00Z',
        items: [],
      },
    } as never)

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/delivery-notes/9/']}>
          <Routes>
            <Route path="/delivery-notes/:id/" element={<DeliveryNoteDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    const delBtn = await screen.findByRole('button', { name: /delete delivery note/i })
    expect(delBtn).toBeDisabled()
    expect(screen.getByText(/mark this delivery note as pending first/i)).toBeInTheDocument()
  })

  it('uses Modal for deliver dialog: focuses input, shows errors inside, and respects Escape/busy', async () => {
    vi.mocked(fetchDeliveryNote).mockResolvedValue({
      data: {
        id: 9,
        delivery_number: 'DN-2026-0001',
        quote: { id: 42 },
        customer: { id: 1, name: 'Orion Corp', phone: '555-0100' },
        company: sampleQuote.company,
        status: 'pending',
        delivery_date: null,
        received_by: '',
        created_at: '2026-04-02T10:00:00Z',
        items: [],
      },
    } as never)
    vi.mocked(deliverDeliveryNote).mockRejectedValueOnce({
      isAxiosError: true,
      response: { data: { detail: 'Already delivered elsewhere.' } },
    })

    const user = userEvent.setup()
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/delivery-notes/9/']}>
          <Routes>
            <Route path="/delivery-notes/:id/" element={<DeliveryNoteDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    await user.click(await screen.findByRole('button', { name: /mark as delivered/i }))
    const dialog = screen.getByRole('dialog', { name: /mark as delivered/i })
    expect(dialog).toBeInTheDocument()

    const input = screen.getByLabelText(/received by/i)
    await waitFor(() => expect(input).toHaveFocus())

    // Error shows inside the modal dialog
    await user.type(input, 'Sam')
    await user.click(screen.getByRole('button', { name: /confirm delivery/i }))
    expect(await screen.findByText('Already delivered elsewhere.')).toBeInTheDocument()
    expect(dialog).toContainElement(screen.getByText('Already delivered elsewhere.'))

    // Escape closes when not busy
    fireEvent(dialog, new Event('cancel', { cancelable: true }))
    fireEvent(dialog, new Event('close'))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    // While delivering (busy), Escape is prevented
    vi.mocked(deliverDeliveryNote).mockImplementationOnce(() => new Promise(() => {}))
    await user.click(screen.getByRole('button', { name: /mark as delivered/i }))
    const busyDialog = screen.getByRole('dialog', { name: /mark as delivered/i })
    await user.click(screen.getByRole('button', { name: /confirm delivery/i }))
    const cancelEvt = new Event('cancel', { cancelable: true })
    fireEvent(busyDialog, cancelEvt)
    expect(cancelEvt.defaultPrevented).toBe(true)
  })
})

describe('Delivery notes list customer_id filter & late-evening local calendar day', () => {
  it('filters DeliveryNotesPage by customer_id when a customer is picked', async () => {
    vi.mocked(fetchDeliveryNotes).mockResolvedValue({
      data: {
        results: [],
        count: 0,
        page: 1,
        num_pages: 1,
        page_size: 10,
        has_next: false,
        has_previous: false,
        start_index: 0,
        end_index: 0,
        customer_id: '',
        status: '',
        date_from: '',
        date_to: '',
      },
    } as never)
    vi.mocked(searchQuoteCustomers).mockResolvedValue({
      data: {
        results: [
          { id: 1, name: 'Ali', phone: '' },
          { id: 2, name: 'Khalid Ali Co.', phone: '' },
        ],
        total: 2,
      },
    } as never)

    const user = userEvent.setup()
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/delivery-notes/']}>
          <Routes>
            <Route path="/delivery-notes/" element={<DeliveryNotesPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    await waitFor(() => expect(fetchDeliveryNotes).toHaveBeenCalledTimes(1))
    await user.click(screen.getByRole('button', { name: /filter by customer/i }))
    await user.click(await screen.findByRole('button', { name: 'Ali' }))

    await waitFor(() => expect(fetchDeliveryNotes).toHaveBeenCalledTimes(2))
    expect(vi.mocked(fetchDeliveryNotes).mock.calls[1][0]).toMatchObject({
      customer_id: '1',
    })
    expect(vi.mocked(fetchDeliveryNotes).mock.calls[1][0]).not.toHaveProperty('customer')
  })

  it('shows the same local calendar day on quote detail, list, and PDF for a late-evening UTC quote', async () => {
    const lateUtc = '2026-03-10T22:30:00+00:00'
    const expectedDay = new Date(lateUtc).getDate()
    const lateQuote: QuoteDetail = {
      ...sampleQuote,
      quote_date: lateUtc,
      created_at: lateUtc,
    }
    vi.mocked(fetchQuote).mockResolvedValue({ data: lateQuote } as never)

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/']}>
          <Routes>
            <Route
              path="/quotes/:id/"
              element={
                <>
                  <QuoteDetailPage />
                  <QuoteTable
                    results={[
                      {
                        id: 42,
                        customer: lateQuote.customer,
                        quote_date: lateQuote.quote_date,
                        created_at: lateQuote.created_at,
                        total: lateQuote.total,
                        status: lateQuote.status,
                        locked: false,
                      },
                    ]}
                    count={1}
                    error={null}
                    onRetry={() => {}}
                    loading={false}
                    hasData
                    hasFilters={false}
                    busy={false}
                    onDelete={() => {}}
                  />
                </>
              }
            />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    const detailHeading = await screen.findByText(/Created on /i)
    const pdfDate = formatPdfDate(quoteToPdfModel(lateQuote).date)
    const tableDayPattern = new RegExp(`Mar\\s+${expectedDay},\\s+2026`)
    const detailDayPattern = new RegExp(`March\\s+${expectedDay},\\s+2026`)
    const pdfDayPattern = new RegExp(`^${expectedDay}\\s+Mar\\s+2026$`)

    expect(detailHeading.textContent).toMatch(detailDayPattern)
    expect(screen.getByText(tableDayPattern)).toBeInTheDocument()
    expect(pdfDate).toMatch(pdfDayPattern)
  })
})

describe('Quote form validation, tax change warning, lock, leave guard, preselect (A, C, D, H)', () => {
  it('rejects non-whole quantities like "1e3" before sending and warns on tax rate change', async () => {
    vi.mocked(fetchQuote).mockResolvedValue({ data: sampleQuote } as never)
    vi.mocked(updateQuote).mockResolvedValue({ data: sampleQuote } as never)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/edit/']}>
          <Routes>
            <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByText(/Edit Quote #42/)).toBeInTheDocument()
    // Saved at 15%, live tax is now 16% -> warning + preview at 16%
    expect(
      screen.getByText(/saved with 15%.*change it to 16%/i),
    ).toBeInTheDocument()
    expect(screen.getByText('SAR 116.00')).toBeInTheDocument()

    // Enter "1e3" in quantity -> should NOT parse as 1 and should block submit
    const qtyInput = screen.getByLabelText(/qty/i)
    await user.clear(qtyInput)
    await user.type(qtyInput, '1e3')
    await user.click(screen.getByRole('button', { name: /update quote/i }))

    expect(updateQuote).not.toHaveBeenCalled()
    expect(screen.getAllByText(/whole number/i).length).toBeGreaterThan(0)
  })

  it('starts a new quote with the server defaults, which are not unsaved work', async () => {
    vi.mocked(fetchQuoteFormOptions).mockResolvedValue({
      data: { ...sampleOptions, defaults: { company_profile: 10, tax_profile: 5 } },
    } as never)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/add/']}>
          <Routes>
            <Route path="/quotes/add/" element={<QuoteFormPage />} />
            <Route path="/quotes/" element={<p>The quote list</p>} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    const company = await screen.findByLabelText(/select company/i)
    const tax = screen.getByLabelText(/select tax profile/i)
    expect(company).toHaveValue('10')
    expect(tax).toHaveValue('5')
    expect(screen.queryByText(/this quote has no tax/i)).not.toBeInTheDocument()

    // Without a tax the form says so, and nothing is blocked.
    await user.selectOptions(tax, '')
    expect(screen.getByText(/this quote has no tax/i)).toBeInTheDocument()

    await user.selectOptions(tax, '5')
    await user.click(screen.getByRole('link', { name: 'Cancel' }))
    expect(await screen.findByText('The quote list')).toBeInTheDocument()
  })

  it('stays on the quote after saving its changes', async () => {
    vi.mocked(fetchQuote).mockResolvedValue({ data: sampleQuote } as never)
    vi.mocked(updateQuote).mockResolvedValue({ data: sampleQuote } as never)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/edit/']}>
          <Routes>
            <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
            <Route path="/quotes/:id/" element={<p>Quote page</p>} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    await user.click(await screen.findByRole('button', { name: /update quote/i }))
    expect(await screen.findByText('Quote page')).toBeInTheDocument()
    expect(screen.getByText('Quote updated.')).toBeInTheDocument()
  })

  it('sends updated_at on edit save and asks before leaving with unsaved changes', async () => {
    vi.mocked(fetchQuote).mockResolvedValue({ data: sampleQuote } as never)
    vi.mocked(updateQuote).mockResolvedValue({ data: sampleQuote } as never)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/edit/']}>
          <Routes>
            <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
            <Route path="/quotes/" element={<div>Quotes List</div>} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByText(/Edit Quote #42/)).toBeInTheDocument()
    const qtyInput = screen.getByLabelText(/qty/i)
    await user.clear(qtyInput)
    await user.type(qtyInput, '3')

    // Trying to leave via Cancel link triggers discard confirmation
    await user.click(screen.getByRole('link', { name: 'Cancel' }))
    expect(await screen.findByText(/discard unsaved changes/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /keep editing/i }))

    // Submitting sends updated_at
    await user.click(screen.getByRole('button', { name: /update quote/i }))
    await waitFor(() => expect(updateQuote).toHaveBeenCalled())
    expect(vi.mocked(updateQuote).mock.calls[0][1]).toMatchObject({
      updated_at: '2026-04-02T12:00:00Z',
    })
  })

  it('blocks direct edit URL for a locked quote with an explanation', async () => {
    const lockedQuote: QuoteDetail = {
      ...sampleQuote,
      delivery_notes: [{ id: 9, delivery_number: 'DN-2026-0001', status: 'pending' }],
    }
    vi.mocked(fetchQuote).mockResolvedValue({ data: lockedQuote } as never)

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/edit/']}>
          <Routes>
            <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(
      await screen.findByText(/locked for editing because it has a delivery note/i),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /update quote/i })).toBeNull()
    expect(screen.getByRole('link', { name: /DN-2026-0001/ })).toHaveAttribute(
      'href',
      '/delivery-notes/9/',
    )
  })

  it('preselects the customer from CustomerDetailPage + New Quote link', async () => {
    vi.mocked(getCustomerProfile).mockResolvedValue({
      data: {
        customer: { id: 2, name: 'Beta Labs', phone: '555-0200' },
        stats: {
          total_documents: 0,
          quotes: { count: 0, total: '0.00' },
          delivery_notes: { count: 0, delivered: 0 },
          first_activity: null,
          last_activity: null,
        },
        documents: { quotes: [], delivery_notes: [] },
      },
    } as never)

    const user = userEvent.setup()
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/customers/2/']}>
          <Routes>
            <Route path="/customers/:id/" element={<CustomerDetailPage />} />
            <Route path="/quotes/add/" element={<QuoteFormPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    const newQuoteLink = await screen.findByRole('link', { name: /\+ new quote/i })
    expect(newQuoteLink).toHaveAttribute('href', '/quotes/add/?customer=2')
    await user.click(newQuoteLink)

    const customerInput = await screen.findByLabelText(/select customer/i)
    await waitFor(() => expect(customerInput).toHaveValue('Beta Labs - 555-0200'))
    expect(createQuote).not.toHaveBeenCalled()

    // Also verify beforeunload is NOT armed before user makes changes
    const evt = new Event('beforeunload', { cancelable: true })
    fireEvent(window, evt)
    expect(evt.defaultPrevented).toBe(false)
  })

  it('blocks huge line total (60000000 x 2) before sending and arms beforeunload when dirty', async () => {
    vi.mocked(fetchQuote).mockResolvedValue({ data: sampleQuote } as never)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/edit/']}>
          <Routes>
            <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByText(/Edit Quote #42/)).toBeInTheDocument()
    const priceInput = screen.getByLabelText(/sales price/i)
    const qtyInput = screen.getByLabelText(/qty/i)
    await user.clear(priceInput)
    await user.type(priceInput, '60000000')
    await user.clear(qtyInput)
    await user.type(qtyInput, '2')

    expect(screen.getByText(/line total cannot exceed 99,999,999\.99/i)).toBeInTheDocument()

    // beforeunload is armed when dirty
    const evt = new Event('beforeunload', { cancelable: true })
    fireEvent(window, evt)
    expect(evt.defaultPrevented).toBe(true)

    await user.click(screen.getByRole('button', { name: /update quote/i }))
    expect(updateQuote).not.toHaveBeenCalled()
  })

  it('keeps stored rate for a paused tax without showing a change warning', async () => {
    const pausedQuote: QuoteDetail = {
      ...sampleQuote,
      tax_profile: { id: 99, name: 'Legacy VAT', rate: '0.1500', percentage: 15 },
      tax_rate: '0.1500',
      effective_tax_rate: '0.1500',
      effective_tax_rate_percentage: 15,
      tax_display_name: 'Legacy VAT',
    }
    vi.mocked(fetchQuote).mockResolvedValue({ data: pausedQuote } as never)

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/edit/']}>
          <Routes>
            <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByText(/Edit Quote #42/)).toBeInTheDocument()
    expect(screen.queryByText(/saving will change it/i)).toBeNull()
    expect(screen.getByText('SAR 115.00')).toBeInTheDocument()
  })
})

describe('finding quotes', () => {
  function answer(customerName: string) {
    return {
      data: {
        results: [
          {
            id: 1,
            customer: { id: 1, name: customerName, phone: '' },
            quote_date: null,
            created_at: null,
            total: '1.00',
            status: 'active',
            locked: false,
          },
        ],
        count: 1,
        page: 1,
        num_pages: 1,
        has_next: false,
        has_previous: false,
      },
    } as never
  }

  function Address() {
    return <output aria-label="address">{useLocation().search}</output>
  }

  it('applies by itself, keeps the address, and ignores an answer that arrives late', async () => {
    let answerSlowly: (value: never) => void = () => {}
    vi.mocked(fetchQuotes).mockImplementation((params) => {
      if (params?.search === 'pum') return new Promise((resolve) => (answerSlowly = resolve))
      return Promise.resolve(answer(params?.search ? `Found ${params.search}` : 'Everyone'))
    })
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/?page=3']}>
          <Routes>
            <Route
              path="/quotes/"
              element={
                <>
                  <QuotesPage />
                  <Address />
                </>
              }
            />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )
    await screen.findByText('Everyone')
    expect(screen.queryByRole('button', { name: 'Filter' })).not.toBeInTheDocument()

    const box = screen.getByRole('searchbox', { name: 'Search' })
    await user.type(box, 'pum')
    await waitFor(() =>
      expect(fetchQuotes).toHaveBeenLastCalledWith(expect.objectContaining({ search: 'pum', page: 1 })),
    )
    // One request for the word, not one for every letter.
    expect(fetchQuotes).toHaveBeenCalledTimes(2)

    await user.type(box, 'p ')
    await screen.findByText('Found pump')
    answerSlowly(answer('Old answer'))
    await user.selectOptions(screen.getByLabelText('Status'), 'accepted')

    await waitFor(() =>
      expect(fetchQuotes).toHaveBeenLastCalledWith(
        expect.objectContaining({ search: 'pump', status: 'accepted' }),
      ),
    )
    expect(screen.queryByText('Old answer')).not.toBeInTheDocument()
    expect(screen.getByLabelText('address')).toHaveTextContent('?search=pump&status=accepted')

    await user.click(screen.getByRole('button', { name: 'Clear' }))
    await waitFor(() => expect(screen.getByLabelText('address')).toHaveTextContent(/^$/))
    expect(box).toHaveValue('')
  })
})

describe('duplicating a quote', () => {
  it('opens a filled new quote, saves nothing until asked, and says what was not kept', async () => {
    vi.mocked(fetchQuoteCopy).mockResolvedValue({
      data: {
        customer: { id: 2, name: 'Beta Labs', phone: '555-0200' },
        company_profile: null,
        company_note: 'The company "Old Co" is no longer active. Choose a company.',
        tax_profile: 5,
        tax_note: null,
        tax_percentage: 15,
        discount_type: 'percent',
        discount_value: '10.00',
        items: [
          {
            product: { ...sampleQuote.items[0].product, name: 'Precision Valve Mk2' },
            unit_price: '90.00',
            cost_price: '70.00',
            quantity: 4,
          },
        ],
      },
    } as never)
    vi.mocked(createQuote).mockResolvedValue({ data: sampleQuote } as never)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/add/?duplicate=42']}>
          <Routes>
            <Route path="/quotes/add/" element={<QuoteFormPage />} />
            <Route path="/quotes/:id/" element={<p>Saved quote</p>} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByDisplayValue('Precision Valve Mk2')).toBeInTheDocument()
    expect(fetchQuoteCopy).toHaveBeenCalledWith(42)
    expect(screen.getByDisplayValue('Beta Labs - 555-0200')).toBeInTheDocument()
    expect(screen.getByLabelText(/sales price/i)).toHaveValue('90.00')
    expect(screen.getByLabelText(/qty/i)).toHaveValue('4')
    expect(screen.getByLabelText(/select tax profile/i)).toHaveValue('5')
    expect(screen.getByText(/the copied quote used 15%.*will use 16%/i)).toBeInTheDocument()
    expect(screen.getByText(/"Old Co" is no longer active/)).toBeInTheDocument()
    expect(createQuote).not.toHaveBeenCalled()

    await user.selectOptions(screen.getByLabelText(/select company/i), '10')
    expect(screen.queryByText(/no longer active/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /create quote/i }))

    expect(await screen.findByText('Saved quote')).toBeInTheDocument()
    expect(createQuote).toHaveBeenCalledWith({
      customer: 2,
      company_profile: 10,
      tax_profile: 5,
      discount_type: 'percent',
      discount_value: '10.00',
      items: [{ product: 7, unit_price: '90.00', cost_price: '70.00', quantity: 4 }],
    })
  })
})

describe('discount and profit while typing', () => {
  it('shows totals after the discount, warns about a loss, and still saves', async () => {
    vi.mocked(fetchQuoteCopy).mockResolvedValue({
      data: {
        customer: { id: 2, name: 'Beta Labs', phone: '' },
        company_profile: 10,
        company_note: null,
        tax_profile: 5,
        tax_note: null,
        tax_percentage: 16,
        discount_type: '',
        discount_value: '0.00',
        items: [
          {
            product: sampleQuote.items[0].product,
            unit_price: '100.00',
            cost_price: '80.00',
            quantity: 1,
          },
        ],
      },
    } as never)
    vi.mocked(createQuote).mockResolvedValue({ data: sampleQuote } as never)
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/add/?duplicate=42']}>
          <Routes>
            <Route path="/quotes/add/" element={<QuoteFormPage />} />
            <Route path="/quotes/:id/" element={<p>Saved quote</p>} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )
    const amount = (term: string) =>
      screen.getByText(term, { selector: 'dt' }).nextElementSibling?.textContent?.replace(/\s/g, ' ')

    expect(await screen.findByText('Grand Total')).toBeInTheDocument()
    expect(amount('Grand Total')).toBe('SAR 116.00')
    expect(amount('Profit (not printed)')).toBe('SAR 20.00 (25.00%)')

    await user.type(screen.getByLabelText('Discount'), '30')
    expect(amount('Discount taken off')).toBe('-SAR 30.00')
    expect(amount('Tax Amount')).toBe('SAR 11.20')
    expect(amount('Grand Total')).toBe('SAR 81.20')
    expect(screen.getByText(/below cost after the discount/i)).toBeInTheDocument()
    expect(screen.getByText(/this quote makes a loss/i)).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Discount type'), 'amount')
    expect(amount('Discount taken off')).toBe('-SAR 30.00')
    await user.click(screen.getByRole('button', { name: /create quote/i }))
    expect(await screen.findByText('Saved quote')).toBeInTheDocument()
    expect(createQuote).toHaveBeenCalledWith(
      expect.objectContaining({ discount_type: 'amount', discount_value: '30' }),
    )
  })
})

describe('a new product from inside a quote', () => {
  it('is created, put on the line, and keeps the unfinished quote', async () => {
    vi.mocked(searchQuoteProducts).mockResolvedValue({ data: { results: [], total: 0 } } as never)
    vi.mocked(createProduct).mockResolvedValue({
      data: {
        id: 9,
        name: 'Gate Valve',
        description: 'Cast iron.',
        product_type: '',
        manfacturer: 'Acme',
        model_number: 'GV-9',
        cost_price: '40.00',
        selling_price: '55.00',
        profit_margin: 37.5,
        profit_amount: '15.00',
      },
    } as never)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/add/?customer=2']}>
          <Routes>
            <Route path="/quotes/add/" element={<QuoteFormPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    const qty = await screen.findByLabelText(/qty/i)
    await user.clear(qty)
    await user.type(qty, '3')
    await user.click(screen.getByLabelText(/^product/i))
    await user.click(await screen.findByRole('button', { name: '+ New product' }))

    await user.type(screen.getByLabelText(/product name/i), 'Gate Valve')
    await user.type(screen.getByLabelText(/^cost price/i, { selector: '#cost_price' }), '40')
    await user.type(screen.getByLabelText(/selling price/i), '55')
    await user.click(screen.getByRole('button', { name: 'Add Product' }))

    expect(await screen.findByDisplayValue('Gate Valve')).toBeInTheDocument()
    expect(createProduct).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Gate Valve', cost_price: '40', selling_price: '55' }),
    )
    expect(screen.getByLabelText(/sales price/i)).toHaveValue('55.00')
    expect(screen.getByLabelText(/qty/i)).toHaveValue('3')
    expect(screen.getByDisplayValue('Beta Labs - 555-0200')).toBeInTheDocument()
    expect(screen.getByText('Cast iron.')).toBeInTheDocument()
  })
})

describe('Product picker', () => {
  it('shows prices in SAR', async () => {
    vi.mocked(searchQuoteProducts).mockResolvedValue({
      data: {
        results: [
          { id: 3, name: 'Pump', description: '', model_number: 'P-1', manfacturer: '', price: '1000.00' },
        ],
        total: 1,
      },
    } as never)
    const picker = (open: boolean) => (
      <ProductSelectModal
        open={open}
        manufacturers={[]}
        onClose={vi.fn()}
        onSelect={vi.fn()}
        onCreateNew={vi.fn()}
      />
    )
    const { rerender } = render(picker(false))
    rerender(picker(true))
    const choice = await screen.findByRole('button', { name: /Pump/ })
    expect(choice.textContent).toContain('SAR\u00a01000.00')
    expect(choice.textContent).not.toContain('$')
  })
})

describe('Product descriptions on screen', () => {
  const item = sampleQuote.items[0]
  const described = (name: string, description: string, id = item.product.id) => ({
    ...item,
    id,
    product: { ...item.product, id, name, description },
  })

  it('shows them under the name, two lines until clicked, and not when they repeat it', async () => {
    const user = userEvent.setup()
    const quote = {
      ...sampleQuote,
      items: [item, described('Cable gland', '  CABLE GLAND ', 8)],
    }
    render(<QuoteDetailItems quote={quote} />)

    const text = screen.getByRole('button', { name: /Brass body/ })
    expect(text.textContent).toBe('Brass body, 25 mm ports.\nSpring return.')
    expect(text).toHaveClass('line-clamp-2')
    expect(text).toHaveAttribute('title', text.textContent)
    await user.click(text)
    expect(text).not.toHaveClass('line-clamp-2')
    expect(screen.getAllByRole('button')).toHaveLength(1)
  })

  it('shows them on a delivery note', async () => {
    vi.mocked(fetchDeliveryNote).mockResolvedValue({
      data: {
        id: 9,
        delivery_number: 'DN-2026-0001',
        quote: { id: 42 },
        customer: sampleQuote.customer,
        company: sampleQuote.company,
        status: 'pending',
        delivery_date: null,
        received_by: '',
        created_at: '2026-04-03T10:00:00Z',
        items: [{ id: 1, product: item.product, quantity: 1 }],
      },
    } as never)
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/delivery-notes/9/']}>
          <Routes>
            <Route path="/delivery-notes/:id/" element={<DeliveryNoteDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    expect(await screen.findByRole('button', { name: /Brass body/ })).toBeInTheDocument()
  })

  it('shows them in the quote form, keeping what a saved line was quoted with', async () => {
    const user = userEvent.setup()
    vi.mocked(fetchQuote).mockResolvedValue({ data: sampleQuote } as never)
    const live = (id: number, name: string, description: string) => ({
      id,
      name,
      description,
      model_number: '',
      manfacturer: '',
      price: '5.00',
    })
    vi.mocked(searchQuoteProducts).mockResolvedValue({
      data: {
        results: [live(7, 'Precision Valve', 'Changed since'), live(8, 'Pump', 'Cast iron pump')],
        total: 2,
      },
    } as never)
    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/quotes/42/edit/']}>
          <Routes>
            <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )
    expect(await screen.findByRole('button', { name: /Brass body/ })).toBeInTheDocument()
    const field = screen.getByRole('textbox', { name: /^product/i })

    await user.click(field)
    const picked = await screen.findByRole('button', { name: /Cast iron pump/ })
    await user.click(picked)
    expect(screen.getByRole('button', { name: 'Cast iron pump' })).toBeInTheDocument()

    await user.click(field)
    await user.click(await screen.findByRole('button', { name: /Changed since/ }))
    expect(screen.getByRole('button', { name: /Brass body/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Changed since' })).toBeNull()
  })
})
