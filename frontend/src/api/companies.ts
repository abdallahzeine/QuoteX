import { api } from './client'

export type Company = {
  id: number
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
  logo: string | null
  is_active: boolean
}

export type CompanyListParams = {
  q?: string
  status_filter?: string
  page?: number
}

export type CompanyListResponse = {
  count: number
  page: number
  num_pages: number
  page_size: number
  has_next: boolean
  has_previous: boolean
  start_index: number
  end_index: number
  results: Company[]
}

export type CompanyWritePayload = {
  name: string
  email?: string
  phone?: string
  tax_code?: string
  commercial_registration?: string
  terms?: string
  street?: string
  building?: string
  area?: string
  post_code?: string
  add_no?: string
  country?: string
  city?: string
  short_address?: string
  website?: string
  is_active?: boolean
  logo?: File | null
}

const FIELDS = [
  'name',
  'email',
  'phone',
  'tax_code',
  'commercial_registration',
  'terms',
  'street',
  'building',
  'area',
  'post_code',
  'add_no',
  'country',
  'city',
  'short_address',
  'website',
] as const

function toFormData(data: CompanyWritePayload) {
  const fd = new FormData()
  for (const key of FIELDS) {
    const value = data[key]
    if (value !== undefined && value !== null) fd.append(key, value)
  }
  fd.append('is_active', data.is_active ? 'true' : 'false')
  if (data.logo instanceof File) fd.append('logo', data.logo)
  return fd
}

export function listCompanies(params: CompanyListParams = {}) {
  return api.get<CompanyListResponse>('/api/companies/', {
    params: {
      q: params.q || undefined,
      status_filter: params.status_filter || undefined,
      page: params.page || undefined,
    },
  })
}

export function getCompany(id: number) {
  return api.get<Company>(`/api/companies/${id}/`)
}

export function createCompany(data: CompanyWritePayload) {
  return api.post<Company>('/api/companies/', toFormData(data))
}

export function updateCompany(id: number, data: CompanyWritePayload) {
  return api.put<Company>(`/api/companies/${id}/`, toFormData(data))
}

export type CompanyStats = {
  quotes: { count: number; total: number }
  sales_orders: { count: number; total: number }
  invoices: { count: number; total: number; paid: number }
  created_at: string | null
}

export function getCompanyStats(id: number) {
  return api.get<CompanyStats>(`/api/companies/${id}/stats/`)
}

export function deleteCompany(id: number, options: { force?: boolean } = {}) {
  return api.delete(`/api/companies/${id}/`, {
    params: options.force ? { force: '1' } : undefined,
  })
}

export type CompanyDeleteRestriction = {
  code: 'restricted'
  detail: string
  stats: { quotes: number; sales_orders: number; invoices: number }
}
