import { api } from './client'

export type ChartData = {
  labels: string[]
  values: number[]
}

export type DashboardData = {
  total_quotes: number
  total_products: number
  total_customers: number
  total_revenue: number
  revenue_chart: ChartData
  sales_chart: ChartData
  last_updated: string
}

export function fetchDashboard() {
  return api.get<DashboardData>('/api/dashboard/')
}
