import { api } from './client'

export type Customer = {
  id: number
  name: string
  phone: string
}

export type CustomerListResponse = {
  count: number
  page: number
  num_pages: number
  page_size: number
  has_next: boolean
  has_previous: boolean
  start_index: number
  end_index: number
  results: Customer[]
}

export type CustomerCreatePayload = {
  name: string
  phone?: string
}

export function fetchCustomers(params?: {
  page?: number
  search?: string
  ordering?: string
}) {
  return api.get<CustomerListResponse>('/api/customers/', { params })
}

export function createCustomer(data: CustomerCreatePayload) {
  return api.post<Customer>('/api/customers/', data)
}

export function updateCustomer(id: number, data: CustomerCreatePayload) {
  return api.put<Customer>(`/api/customers/${id}/`, data)
}

export function deleteCustomer(id: number) {
  return api.delete(`/api/customers/${id}/`)
}

// ---- Customer profile: stats + related documents + actions ----

export type CustomerDoc = {
  id: number
  number: string | null
  date: string | null
  status: string
  total?: string
  paid_at?: string | null
}

export type CustomerProfile = {
  customer: Customer
  stats: {
    total_documents: number
    quotes: { count: number; total: string }
    sales_orders: { count: number; total: string }
    delivery_notes: { count: number; delivered: number }
    invoices: {
      count: number
      total: string
      paid: number
      outstanding: string
    }
    outstanding_balance: string
    open_actions: number
    first_activity: string | null
    last_activity: string | null
  }
  documents: {
    quotes: CustomerDoc[]
    sales_orders: CustomerDoc[]
    delivery_notes: CustomerDoc[]
    invoices: CustomerDoc[]
  }
  actions: CustomerAction[]
}

export function getCustomerProfile(id: number) {
  return api.get<CustomerProfile>(`/api/customers/${id}/profile/`)
}

// ---- Follow-up actions (per-customer to-do list) ----

export type CustomerAction = {
  id: number
  title: string
  note: string
  done: boolean
  due_date: string | null
  created_at: string | null
  updated_at: string | null
}

export type CustomerActionWritePayload = {
  title?: string
  note?: string
  due_date?: string | null
  done?: boolean
}

export function listCustomerActions(customerId: number) {
  return api.get<{ results: CustomerAction[] }>(
    `/api/customers/${customerId}/actions/`,
  )
}

export function createCustomerAction(
  customerId: number,
  data: CustomerActionWritePayload,
) {
  return api.post<CustomerAction>(`/api/customers/${customerId}/actions/`, data)
}

export function updateCustomerAction(
  customerId: number,
  actionId: number,
  data: CustomerActionWritePayload,
) {
  return api.patch<CustomerAction>(
    `/api/customers/${customerId}/actions/${actionId}/`,
    data,
  )
}

export function deleteCustomerAction(customerId: number, actionId: number) {
  return api.delete(`/api/customers/${customerId}/actions/${actionId}/`)
}
