import { api } from './client'

export type Product = {
  id: number
  name: string
  description: string
  product_type: string
  manfacturer: string
  model_number: string
  cost_price: string
  selling_price: string
  profit_margin: number
  profit_amount: string
}

export type ProductPayload = {
  name: string
  description: string
  product_type: string
  manfacturer: string
  model_number: string
  cost_price: string | number
  selling_price: string | number
}

export type ProductListResponse = {
  results: Product[]
  count: number
  page: number
  num_pages: number
  page_size: number
  has_next: boolean
  has_previous: boolean
  start_index: number
  end_index: number
  search: string
}

export type BulkDeleteResponse = {
  deleted: number
  blocked: number
}

export function fetchProducts(params?: { search?: string; page?: number }) {
  return api.get<ProductListResponse>('/api/products/', { params })
}

export function fetchProduct(id: number) {
  return api.get<Product>(`/api/products/${id}/`)
}

export function createProduct(data: ProductPayload) {
  return api.post<Product>('/api/products/', data)
}

export function updateProduct(id: number, data: ProductPayload) {
  return api.put<Product>(`/api/products/${id}/`, data)
}

export function deleteProduct(id: number) {
  return api.delete(`/api/products/${id}/`)
}

export function bulkDeleteProducts(ids: number[]) {
  return api.post<BulkDeleteResponse>('/api/products/bulk-delete/', { ids })
}

export type ExtractedProduct = {
  name: string
  description: string
  product_type: string
  manfacturer: string
  model_number: string
  detected_price: string | null
  source: string | null
  duplicate: null | { id: number; name: string }
}

export type ExtractProductsResponse = {
  products: ExtractedProduct[]
}

export type CommitImportResponse = {
  created: number
}

export type CommitImportError = {
  index: number
  fields: Record<string, string[]>
}

export type CommitImportErrorResponse = {
  errors: CommitImportError[]
}

export function extractProducts(files: File[]) {
  const form = new FormData()
  for (const file of files) form.append('files', file)
  return api.post<ExtractProductsResponse>('/api/products/import/extract/', form)
}

export function commitImportedProducts(products: ProductPayload[]) {
  return api.post<CommitImportResponse>('/api/products/import/commit/', { products })
}
