import type { ReactNode } from 'react'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getCompany } from '../../../api/companies'
import { fetchDeliveryNote } from '../../../api/deliveryNotes'
import { fetchInvoice } from '../../../api/invoices'
import { fetchPrintTemplate, type DocumentType } from '../../../api/printTemplates'
import { fetchQuote } from '../../../api/quotes'
import { fetchSalesOrder } from '../../../api/salesOrders'
import { ToastProvider } from '../../../components/ui/ToastProvider'
import DeliveryNoteDetailPage from '../../../pages/DeliveryNoteDetailPage'
import InvoiceDetailPage from '../../../pages/InvoiceDetailPage'
import QuoteDetailPage from '../../../pages/QuoteDetailPage'
import SalesOrderDetailPage from '../../../pages/SalesOrderDetailPage'
import {
  deliveryNoteToPdfModel,
  invoiceToPdfModel,
  quoteToPdfModel,
  salesOrderToPdfModel,
} from '../adapters'
import { renderPdf } from '../render/client'
import { testConfig, testModel, testResponse } from './testSupport'

vi.mock('../../../api/companies', () => ({ getCompany: vi.fn() }))
vi.mock('../../../api/printTemplates', () => ({ fetchPrintTemplate: vi.fn() }))
vi.mock('../../../api/quotes', () => ({ fetchQuote: vi.fn() }))
vi.mock('../../../api/salesOrders', () => ({ fetchSalesOrder: vi.fn() }))
vi.mock('../../../api/deliveryNotes', () => ({ fetchDeliveryNote: vi.fn() }))
vi.mock('../../../api/invoices', () => ({ fetchInvoice: vi.fn() }))
vi.mock('../adapters', () => ({
  quoteToPdfModel: vi.fn(),
  salesOrderToPdfModel: vi.fn(),
  deliveryNoteToPdfModel: vi.fn(),
  invoiceToPdfModel: vi.fn(),
}))
vi.mock('../render/client', () => ({
  renderPdf: vi.fn(),
  pdfFileName: () => 'document.pdf',
}))

const company = { id: 3, name: 'Northstar', email: '', phone: '', tax_code: '', full_address: '' }

const document_ = {
  id: 7,
  status: 'confirmed',
  customer: { id: 1, name: 'Acme', phone: '' },
  company,
  created_at: '2026-04-01T00:00:00Z',
  items: [],
  subtotal: '0',
  tax_amount: '0',
  total: '0',
  total_cost: '0',
  total_profit: '0',
  profit_margin_percentage: 0,
  effective_tax_rate_percentage: 0,
  tax_display_name: '',
}

type Case = {
  type: DocumentType
  page: ReactNode
  adapter: (...args: never[]) => unknown
  load: () => void
  payload: object
}

function respond(fetcher: unknown, payload: object) {
  vi.mocked(fetcher as () => Promise<unknown>).mockResolvedValue({ data: payload })
}

function makeCase(
  type: DocumentType,
  page: ReactNode,
  fetcher: unknown,
  adapter: Case['adapter'],
  extra: object,
): Case {
  const payload = { ...document_, ...extra }
  return { type, page, adapter, payload, load: () => respond(fetcher, payload) }
}

const cases: Case[] = [
  makeCase('quote', <QuoteDetailPage />, fetchQuote, quoteToPdfModel, {
    sales_order: null,
    delivery_notes: [],
    invoices: [],
  }),
  makeCase('sales_order', <SalesOrderDetailPage />, fetchSalesOrder, salesOrderToPdfModel, {
    order_number: 'SO-7',
    quote: { id: 1 },
    delivery_notes: [],
    invoice: null,
  }),
  makeCase('delivery_note', <DeliveryNoteDetailPage />, fetchDeliveryNote, deliveryNoteToPdfModel, {
    delivery_number: 'DN-7',
    sales_order: null,
    quote: null,
    invoices: [],
    received_by: '',
    delivery_date: null,
  }),
  makeCase('invoice', <InvoiceDetailPage />, fetchInvoice, invoiceToPdfModel, {
    invoice_number: 'INV-7',
    status: 'unpaid',
    sales_order: null,
    quote: null,
    delivery_note: null,
    paid_at: null,
    payment_method: '',
    payment_reference: '',
  }),
]

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:pdf')
  URL.revokeObjectURL = vi.fn()
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  vi.mocked(getCompany).mockResolvedValue({ data: company } as never)
  vi.mocked(fetchPrintTemplate).mockImplementation(
    async (type) => ({ data: testResponse(testConfig(type)) }) as never,
  )
  vi.mocked(renderPdf).mockResolvedValue(new Uint8Array([1]))
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.clearAllMocks()
})

describe('detail pages', () => {
  it.each(cases)('$type makes its PDF with its own adapter and template', async (entry) => {
    entry.load()
    const model = testModel(entry.type)
    vi.mocked(entry.adapter as () => unknown).mockReturnValue(model)
    const printPage = vi.fn()
    vi.stubGlobal('print', printPage)
    const user = userEvent.setup()

    render(
      <ToastProvider>
        <MemoryRouter initialEntries={['/documents/7/']}>
          <Routes>
            <Route path="/documents/:id/" element={entry.page} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>,
    )

    const download = await screen.findByRole('button', { name: 'Download PDF' })
    await waitFor(() => expect(download).toBeEnabled())
    expect(screen.getByRole('button', { name: 'Preview' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Print' })).toBeEnabled()
    await user.click(download)

    await waitFor(() => expect(renderPdf).toHaveBeenCalled())
    expect(entry.adapter).toHaveBeenCalledWith(entry.payload, company)
    expect(fetchPrintTemplate).toHaveBeenCalledWith(entry.type)
    expect(vi.mocked(renderPdf).mock.calls[0][0]).toEqual({
      config: testConfig(entry.type),
      model,
    })
    expect(printPage).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })
})
