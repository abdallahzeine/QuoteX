import { api } from './client'

export type Tax = {
  id: number
  name: string
  /** 15 for a rate of 15%. */
  percentage: number
  description: string
  is_active: boolean
  created_at: string
}

export type TaxPayload = {
  name: string
  /** As typed: "15" for 15%. */
  percentage: string
  description?: string
  is_active: boolean
}

type TaxListParams = {
  page?: number
  q?: string
}

export type TaxListResponse = {
  results: Tax[]
  count: number
  page: number
  num_pages: number
  has_next: boolean
  has_previous: boolean
  start_index: number
  end_index: number
}

export function fetchTaxes(params: TaxListParams = {}) {
  return api.get<TaxListResponse>('/api/taxes/', {
    params: {
      page: params.page,
      q: params.q || undefined,
    },
  })
}

export function createTax(data: TaxPayload) {
  return api.post<Tax>('/api/taxes/', data)
}

export function updateTax(id: number, data: TaxPayload) {
  return api.put<Tax>(`/api/taxes/${id}/`, data)
}

export function deleteTax(id: number) {
  return api.delete(`/api/taxes/${id}/`)
}

export function toggleTaxActive(id: number) {
  return api.post<Tax>(`/api/taxes/${id}/toggle/`)
}
