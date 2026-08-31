import { api } from './client'
import type { QuoteCompany, QuoteCustomer, QuoteDetail, QuoteTaxProfile } from './quotes'
import type { DeliveryNoteDetail } from './deliveryNotes'
import type { InvoiceDetail } from './invoices'

// Brief quote reference embedded in sales-order payloads.
// List rows carry only { id }; the detail payload also includes quote_date.
export type SalesOrderQuoteBrief = {
  id: number
  quote_date?: string | null
}

export type SalesOrderProduct = {
  id: number
  name: string
  model_number: string
  manfacturer: string
}

export type SalesOrderItem = {
  id: number
  product: SalesOrderProduct
  unit_price: string
  quantity: number
  total_price: string
}

export type SalesOrderListItem = {
  id: number
  order_number: string
  quote: SalesOrderQuoteBrief
  customer: QuoteCustomer
  status: string
  created_at: string | null
  total: string
}

export type SalesOrderDeliveryNoteBrief = {
  id: number
  delivery_number: string
  status: string
}

export type SalesOrderInvoiceBrief = {
  id: number
  invoice_number: string
  status: string
}

export type SalesOrderDetail = {
  id: number
  order_number: string
  quote: SalesOrderQuoteBrief
  customer: QuoteCustomer
  company: QuoteCompany | null
  tax_profile: QuoteTaxProfile | null
  tax_rate: string
  effective_tax_rate: string
  effective_tax_rate_percentage: number
  tax_display_name: string
  status: string
  created_at: string | null
  items: SalesOrderItem[]
  delivery_notes: SalesOrderDeliveryNoteBrief[]
  invoice: SalesOrderInvoiceBrief | null
  subtotal: string
  tax_amount: string
  total: string
}

export type SalesOrderListParams = {
  page?: number
  customer?: string
  status?: string
  date_from?: string
  date_to?: string
}

export type SalesOrderListResponse = {
  results: SalesOrderListItem[]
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

export function fetchSalesOrders(params: SalesOrderListParams = {}) {
  return api.get<SalesOrderListResponse>('/api/sales-orders/', {
    params: {
      page: params.page,
      customer: params.customer || undefined,
      status: params.status || undefined,
      date_from: params.date_from || undefined,
      date_to: params.date_to || undefined,
    },
  })
}

export function fetchSalesOrder(id: number) {
  return api.get<SalesOrderDetail>(`/api/sales-orders/${id}/`)
}

export function acceptQuote(id: number) {
  return api.post<QuoteDetail>(`/api/quotes/${id}/accept/`)
}

export function unacceptQuote(id: number) {
  return api.post<QuoteDetail>(`/api/quotes/${id}/unaccept/`)
}

export function convertQuoteToSalesOrder(id: number) {
  return api.post<SalesOrderDetail>(`/api/quotes/${id}/convert-to-sales-order/`)
}

export function convertQuoteToDeliveryNote(id: number) {
  return api.post<DeliveryNoteDetail>(`/api/quotes/${id}/convert-to-delivery-note/`)
}

export function convertQuoteToInvoice(id: number) {
  return api.post<InvoiceDetail>(`/api/quotes/${id}/convert-to-invoice/`)
}

export function fulfillSalesOrder(id: number) {
  return api.post<SalesOrderDetail>(`/api/sales-orders/${id}/fulfill/`)
}

export function unfulfillSalesOrder(id: number) {
  return api.post<SalesOrderDetail>(`/api/sales-orders/${id}/unfulfill/`)
}

export function revertSalesOrderToQuote(id: number) {
  return api.post<QuoteDetail>(`/api/sales-orders/${id}/revert-to-quote/`)
}
