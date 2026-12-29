import { api } from './client'

export type QuoteCustomer = {
  id: number
  name: string
  phone: string
}

export type QuoteCompany = {
  id: number | null
  name: string
  email: string
  phone: string
  tax_code: string
  commercial_registration: string
  terms: string
  street: string
  building: string
  area: string
  post_code: string
  add_no: string
  country: string
  city: string
  short_address: string
  website: string
  full_address: string
  logo: string | null
}

export type QuoteTaxProfile = {
  id: number
  name: string
  rate: string
  percentage: number
  is_active?: boolean
}

export type QuoteProduct = {
  id: number
  name: string
  model_number: string
  manfacturer: string
  description: string
  cost_price: string | null
  selling_price: string | null
  price: string
}

type QuoteItem = {
  id: number
  product: QuoteProduct
  unit_price: string
  cost_price: string
  quantity: number
  total_price: string
  item_cost_total: string
  item_profit: string
  item_profit_margin: number
}

/** '' when the quote has no discount. */
export type DiscountType = '' | 'percent' | 'amount'

export type QuoteListItem = {
  id: number
  customer: QuoteCustomer
  quote_date: string | null
  created_at: string | null
  total: string
  status: string
  /** Has a delivery note: can't be edited or deleted. */
  locked: boolean
}

type QuoteDeliveryNoteBrief = {
  id: number
  delivery_number: string
  status: string
}

export type QuoteDetail = {
  id: number
  status: string
  delivery_notes: QuoteDeliveryNoteBrief[]
  customer: QuoteCustomer
  company: QuoteCompany | null
  tax_profile: QuoteTaxProfile | null
  tax_rate: string
  effective_tax_rate: string
  effective_tax_rate_percentage: number
  tax_display_name: string
  quote_date: string | null
  created_at: string | null
  updated_at: string | null
  items: QuoteItem[]
  subtotal: string
  discount_type: DiscountType
  /** As typed: a percentage or an amount, by `discount_type`. */
  discount_value: string
  discount_amount: string
  /** The subtotal after the discount. */
  net_subtotal: string
  tax_amount: string
  total: string
  total_cost: string
  total_profit: string
  profit_margin_percentage: number
}

type QuoteItemPayload = {
  product: number
  unit_price: string | number
  cost_price: string | number
  quantity: number
}

export type QuoteWritePayload = {
  customer: number
  company_profile?: number | null
  tax_profile?: number | null
  updated_at?: string | null
  discount_type: DiscountType
  discount_value: string
  items: QuoteItemPayload[]
}

type QuoteListParams = {
  page?: number
  search?: string
  status?: string
  customer_id?: string
  date_from?: string
  date_to?: string
}

export type QuoteListResponse = {
  results: QuoteListItem[]
  count: number
  page: number
  num_pages: number
  page_size: number
  has_next: boolean
  has_previous: boolean
  start_index: number
  end_index: number
  customer_id: string
  date_from: string
  date_to: string
}

export type QuoteFormOptions = {
  /** What a new quote starts with. */
  defaults: { company_profile: number | null; tax_profile: number | null }
  customers: QuoteCustomer[]
  companies: { id: number; name: string; city: string }[]
  tax_profiles: { id: number; name: string; percentage: number }[]
  manufacturers: string[]
}

export function fetchQuotes(params: QuoteListParams = {}) {
  return api.get<QuoteListResponse>('/api/quotes/', {
    params: {
      page: params.page,
      search: params.search || undefined,
      status: params.status || undefined,
      customer_id: params.customer_id || undefined,
      date_from: params.date_from || undefined,
      date_to: params.date_to || undefined,
    },
  })
}

export function fetchQuote(id: number) {
  return api.get<QuoteDetail>(`/api/quotes/${id}/`)
}

export function createQuote(data: QuoteWritePayload) {
  return api.post<QuoteDetail>('/api/quotes/', data)
}

export function updateQuote(id: number, data: QuoteWritePayload) {
  return api.put<QuoteDetail>(`/api/quotes/${id}/`, data)
}

export function deleteQuote(id: number) {
  return api.delete(`/api/quotes/${id}/`)
}

export function acceptQuote(id: number) {
  return api.post<QuoteDetail>(`/api/quotes/${id}/accept/`)
}

export function unacceptQuote(id: number) {
  return api.post<QuoteDetail>(`/api/quotes/${id}/unaccept/`)
}

/** What a copy of a quote starts with. */
export type QuoteCopy = {
  customer: QuoteCustomer
  company_profile: number | null
  /** Why the company could not be kept. */
  company_note: string | null
  tax_profile: number | null
  tax_note: string | null
  /** The tax the copied quote used. */
  tax_percentage: number
  discount_type: DiscountType
  discount_value: string
  items: { product: QuoteProduct; unit_price: string; cost_price: string; quantity: number }[]
}

export function fetchQuoteCopy(id: number) {
  return api.get<QuoteCopy>(`/api/quotes/${id}/copy/`)
}

export function fetchQuoteFormOptions() {
  return api.get<QuoteFormOptions>('/api/quotes/form-options/')
}

export function searchQuoteCustomers(search?: string) {
  return api.get<{ results: QuoteCustomer[]; total: number }>('/api/quotes/selectors/customers/', {
    params: { search: search || undefined },
  })
}

export function searchQuoteProducts(params?: { search?: string; manufacturer?: string }) {
  return api.get<{ results: QuoteProduct[]; total: number }>('/api/quotes/selectors/products/', {
    params: {
      search: params?.search || undefined,
      manufacturer: params?.manufacturer || undefined,
    },
  })
}
