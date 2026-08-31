import { api } from './client'
import type { QuoteCompany, QuoteCustomer } from './quotes'

export type DeliveryNoteProduct = {
  id: number
  name: string
  model_number: string
  manfacturer: string
}

export type DeliveryNoteItem = {
  id: number
  product: DeliveryNoteProduct
  quantity: number
}

export type DeliveryNoteSalesOrderBrief = {
  id: number
  order_number: string
  company?: QuoteCompany | null
}

export type DeliveryNoteQuoteBrief = {
  id: number
}

export type DeliveryNoteInvoiceBrief = {
  id: number
  invoice_number: string
  status: string
}

export type DeliveryNoteListItem = {
  id: number
  delivery_number: string
  sales_order: DeliveryNoteSalesOrderBrief | null
  quote: DeliveryNoteQuoteBrief | null
  customer: QuoteCustomer
  status: string
  delivery_date: string | null
  created_at: string | null
}

export type DeliveryNoteDetail = {
  id: number
  delivery_number: string
  sales_order: DeliveryNoteSalesOrderBrief | null
  quote: DeliveryNoteQuoteBrief | null
  customer: QuoteCustomer
  company: QuoteCompany | null
  status: string
  delivery_date: string | null
  received_by: string
  created_at: string | null
  items: DeliveryNoteItem[]
  invoices: DeliveryNoteInvoiceBrief[]
}

export type DeliveryNoteListParams = {
  page?: number
  customer?: string
  status?: string
  date_from?: string
  date_to?: string
}

export type DeliveryNoteListResponse = {
  results: DeliveryNoteListItem[]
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

export function fetchDeliveryNotes(params: DeliveryNoteListParams = {}) {
  return api.get<DeliveryNoteListResponse>('/api/delivery-notes/', {
    params: {
      page: params.page,
      customer: params.customer || undefined,
      status: params.status || undefined,
      date_from: params.date_from || undefined,
      date_to: params.date_to || undefined,
    },
  })
}

export function fetchDeliveryNote(id: number) {
  return api.get<DeliveryNoteDetail>(`/api/delivery-notes/${id}/`)
}

export function createDeliveryNote(salesOrderId: number) {
  return api.post<DeliveryNoteDetail>(`/api/sales-orders/${salesOrderId}/create-delivery-note/`)
}

export function deliverDeliveryNote(id: number, receivedBy?: string) {
  return api.post<DeliveryNoteDetail>(`/api/delivery-notes/${id}/deliver/`, {
    received_by: receivedBy || '',
  })
}

export function undeliverDeliveryNote(id: number) {
  return api.post<DeliveryNoteDetail>(`/api/delivery-notes/${id}/undeliver/`)
}

export function revertDeliveryNote(id: number) {
  return api.post(`/api/delivery-notes/${id}/revert/`)
}
