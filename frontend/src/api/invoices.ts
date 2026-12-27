import { api } from './client'
import type { QuoteCompany, QuoteCustomer, QuoteTaxProfile } from './quotes'

type InvoiceStatus = 'unpaid' | 'paid'

type InvoiceSalesOrderBrief = {
  id: number
  order_number: string
}

type InvoiceQuoteBrief = {
  id: number
}

type InvoiceDeliveryNoteBrief = {
  id: number
  delivery_number: string
}

type InvoiceProduct = {
  id: number
  name: string
  model_number: string
  manfacturer: string
}

type InvoiceItem = {
  id: number
  product: InvoiceProduct
  unit_price: string
  quantity: number
  total_price: string
}

type InvoiceListItem = {
  id: number
  invoice_number: string
  sales_order: InvoiceSalesOrderBrief | null
  quote: InvoiceQuoteBrief | null
  customer: QuoteCustomer
  status: InvoiceStatus
  total: string
  created_at: string | null
}

export type InvoiceDetail = {
  id: number
  invoice_number: string
  sales_order: InvoiceSalesOrderBrief | null
  quote: InvoiceQuoteBrief | null
  delivery_note: InvoiceDeliveryNoteBrief | null
  customer: QuoteCustomer
  company: QuoteCompany | null
  tax_profile: QuoteTaxProfile | null
  tax_rate: string
  effective_tax_rate: string
  effective_tax_rate_percentage: number
  tax_display_name: string
  status: InvoiceStatus
  paid_at: string | null
  payment_method: string
  payment_reference: string
  created_at: string | null
  items: InvoiceItem[]
  subtotal: string
  tax_amount: string
  total: string
}

type InvoiceListParams = {
  page?: number
  customer?: string
  status?: string
  date_from?: string
  date_to?: string
}

export type InvoiceListResponse = {
  results: InvoiceListItem[]
  count: number
  page: number
  num_pages: number
  page_size: number
  has_next: boolean
  has_previous: boolean
  start_index: number
  end_index: number
  customer: string
  status: string
  date_from: string
  date_to: string
}

type InvoicePaymentPayload = {
  payment_method?: string
  payment_reference?: string
}

export function fetchInvoices(params: InvoiceListParams = {}) {
  return api.get<InvoiceListResponse>('/api/invoices/', {
    params: {
      page: params.page,
      customer: params.customer || undefined,
      status: params.status || undefined,
      date_from: params.date_from || undefined,
      date_to: params.date_to || undefined,
    },
  })
}

export function fetchInvoice(id: number) {
  return api.get<InvoiceDetail>(`/api/invoices/${id}/`)
}

export function createInvoiceFromSalesOrder(salesOrderId: number, deliveryNoteId?: number) {
  const url = `/api/sales-orders/${salesOrderId}/create-invoice/`
  return deliveryNoteId === undefined
    ? api.post<InvoiceDetail>(url)
    : api.post<InvoiceDetail>(url, { delivery_note: deliveryNoteId })
}

export function createInvoiceFromDeliveryNote(deliveryNoteId: number) {
  return api.post<InvoiceDetail>(`/api/delivery-notes/${deliveryNoteId}/create-invoice/`)
}

export function markInvoicePaid(id: number, data: InvoicePaymentPayload = {}) {
  return api.post<InvoiceDetail>(`/api/invoices/${id}/mark-paid/`, data)
}

export function markInvoiceUnpaid(id: number) {
  return api.post<InvoiceDetail>(`/api/invoices/${id}/mark-unpaid/`)
}

export function revertInvoice(id: number) {
  return api.post(`/api/invoices/${id}/revert/`)
}
