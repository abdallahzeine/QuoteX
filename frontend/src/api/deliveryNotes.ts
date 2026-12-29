import { api } from './client'
import type { QuoteCompany, QuoteCustomer } from './quotes'

type DeliveryNoteProduct = {
  id: number
  name: string
  model_number: string
  manfacturer: string
  description: string
}

type DeliveryNoteItem = {
  id: number
  product: DeliveryNoteProduct
  quantity: number
}

type DeliveryNoteQuoteBrief = {
  id: number
}

type DeliveryNoteListItem = {
  id: number
  delivery_number: string
  quote: DeliveryNoteQuoteBrief
  customer: QuoteCustomer
  status: string
  delivery_date: string | null
  created_at: string | null
}

export type DeliveryNoteDetail = {
  id: number
  delivery_number: string
  quote: DeliveryNoteQuoteBrief
  customer: QuoteCustomer
  company: QuoteCompany | null
  status: string
  delivery_date: string | null
  received_by: string
  created_at: string | null
  items: DeliveryNoteItem[]
}

type DeliveryNoteListParams = {
  page?: number
  search?: string
  customer_id?: string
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
  customer_id: string
  status: string
  date_from: string
  date_to: string
}

export function fetchDeliveryNotes(params: DeliveryNoteListParams = {}) {
  return api.get<DeliveryNoteListResponse>('/api/delivery-notes/', {
    params: {
      page: params.page,
      search: params.search || undefined,
      customer_id: params.customer_id || undefined,
      status: params.status || undefined,
      date_from: params.date_from || undefined,
      date_to: params.date_to || undefined,
    },
  })
}

export function fetchDeliveryNote(id: number) {
  return api.get<DeliveryNoteDetail>(`/api/delivery-notes/${id}/`)
}

export function convertQuoteToDeliveryNote(quoteId: number) {
  return api.post<DeliveryNoteDetail>(`/api/quotes/${quoteId}/convert-to-delivery-note/`)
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
