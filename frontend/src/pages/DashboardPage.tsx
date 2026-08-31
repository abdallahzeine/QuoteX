import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchDashboard, type DashboardData } from '../api/dashboard'
import { AsyncState } from '../components/ui/AsyncState'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import { ChartPanel } from '../features/dashboard/components/ChartPanel'
import { MetricCard } from '../features/dashboard/components/MetricCard'
import { QuickActionCard } from '../features/dashboard/components/QuickActionCard'
import { usePlotlyCharts } from '../features/dashboard/components/usePlotlyCharts'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'

function formatMoney(n: number) {
  return n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function formatLastUpdated(iso: string) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('en-US', {
    month: 'long',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

function Icon({ d, className = 'w-6 h-6' }: { d: string; className?: string }) {
  return (
    <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d={d} />
    </svg>
  )
}

export default function DashboardPage() {
  const toast = useToast()
  const [data, setData] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const revenueRef = useRef<HTMLDivElement>(null)
  const salesRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!loading && !error && !data) {
      toast.info('No dashboard data available.', { persistent: true })
    }
  }, [loading, error, data, toast])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchDashboard()
      setData(res.data)
    } catch (err) {
      setError(apiErrorMessage(err, 'Failed to load dashboard.'))
      setData(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (!cancelled) void load()
    })
    return () => {
      cancelled = true
    }
  }, [load])

  usePlotlyCharts(revenueRef, salesRef, data)

  return (
    <AsyncState
      loading={loading}
      error={error}
      empty={!data}
      onRetry={() => void load()}
      emptyContent={
        <div className="py-8">
          <p className="text-quotex-text-muted">No dashboard data available.</p>
        </div>
      }
    >
      {data ? (
        <div className="space-y-6">
          <PageHeader
            title="Dashboard Overview"
            description="Monitor your business performance at a glance"
          >
            <div className="flex items-center space-x-2 px-3 py-1.5 bg-quotex-surface border border-quotex-border rounded-lg shadow-sm">
              <Icon
                className="w-4 h-4 text-quotex-success"
                d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
              />
              <span className="text-xs font-medium text-quotex-text">
                Last updated: {formatLastUpdated(data.last_updated)}
              </span>
            </div>
          </PageHeader>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard
              label="Total Quotes"
              value={data.total_quotes}
              tone="primary"
              icon={
                <Icon d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              }
              hint={
                <div className="flex items-center space-x-1 text-xs text-quotex-success">
                  <Icon className="w-3 h-3" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6" />
                  <span>Active pipeline</span>
                </div>
              }
            />
            <MetricCard
              label="Total Products"
              value={data.total_products}
              tone="success"
              icon={<Icon d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4" />}
              hint={
                <div className="flex items-center space-x-1 text-xs text-quotex-success">
                  <Icon className="w-3 h-3" d="M5 13l4 4L19 7" />
                  <span>In catalog</span>
                </div>
              }
            />
            <MetricCard
              label="Total Customers"
              value={data.total_customers}
              tone="secondary"
              icon={
                <Icon d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" />
              }
              hint={
                <div className="flex items-center space-x-1 text-xs text-secondary">
                  <Icon
                    className="w-3 h-3"
                    d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197m13.5-9a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0z"
                  />
                  <span>Active clients</span>
                </div>
              }
            />
            <MetricCard
              label="Total Revenue"
              value={`$${formatMoney(data.total_revenue)}`}
              tone="accent"
              icon={
                <Icon d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              }
              hint={
                <div className="flex items-center space-x-1 text-xs text-quotex-accent">
                  <Icon className="w-3 h-3" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6" />
                  <span>Growth trend</span>
                </div>
              }
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
            <ChartPanel
              className="lg:col-span-3"
              title="Revenue Overview"
              description="Track your business performance over time"
              headerRight={
                <div className="flex items-center space-x-2">
                  <div className="flex items-center space-x-2 px-2.5 py-0.5 bg-quotex-success/10 text-quotex-success rounded-full text-xs font-medium">
                    <div className="w-1.5 h-1.5 bg-quotex-success rounded-full" />
                    <span>Live Data</span>
                  </div>
                </div>
              }
            >
              <div className="relative w-full" style={{ minHeight: 260 }}>
                <div ref={revenueRef} className="w-full h-full" style={{ minHeight: 260 }} />
              </div>
            </ChartPanel>

            <ChartPanel
              title="Sales Breakdown"
              description="By product category"
              titleClassName="text-lg font-semibold text-quotex-text"
              bodyClassName="p-4"
            >
              <div className="relative w-full h-64">
                <div ref={salesRef} className="w-full h-full" />
              </div>
            </ChartPanel>
          </div>

          <Panel padded>
            <h2 className="text-lg font-semibold text-quotex-text mb-3">Quick Actions</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
              <QuickActionCard
                to="/quotes/add/"
                title="New Quote"
                subtitle="Create quote"
                tone="primary"
                icon={<Icon className="w-4 h-4" d="M12 4v16m8-8H4" />}
              />
              <QuickActionCard
                to="/products/"
                title="Manage Products"
                subtitle="View catalog"
                tone="success"
                icon={
                  <Icon
                    className="w-4 h-4"
                    d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"
                  />
                }
              />
              <QuickActionCard
                to="/customers/"
                title="View Customers"
                subtitle="Manage clients"
                tone="secondary"
                icon={
                  <Icon
                    className="w-4 h-4"
                    d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"
                  />
                }
              />
              <QuickActionCard
                to="/companies/"
                title="Companies"
                subtitle="Business profiles"
                tone="accent"
                icon={
                  <Icon
                    className="w-4 h-4"
                    d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4"
                  />
                }
              />
            </div>
          </Panel>
        </div>
      ) : null}
    </AsyncState>
  )
}
