import { useEffect, useState } from 'react'
import { isAxiosError } from 'axios'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  getCompany,
  getCompanyStats,
  type Company,
  type CompanyStats,
} from '../api/companies'
import { AsyncState } from '../components/ui/AsyncState'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import { btnSecondary } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'
import { formatDate, formatMoney } from '../shared/format'

function companyLoadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404) return 'Company not found.'
  return apiErrorMessage(err, 'Failed to load company.')
}

type StatCardProps = {
  label: string
  count: number
  total?: number
  note?: string
  accent?: 'success' | 'error' | 'accent'
}

const accentClasses: Record<NonNullable<StatCardProps['accent']>, string> = {
  success: 'text-quotex-success',
  error: 'text-quotex-error',
  accent: 'text-quotex-accent',
}

function StatCard({ label, count, total, note, accent = 'accent' }: StatCardProps) {
  return (
    <div className="bg-quotex-surface border border-quotex-border rounded-xl shadow-lg p-5">
      <div className="text-sm text-quotex-text-muted mb-2">{label}</div>
      <div className={`text-3xl font-bold ${accentClasses[accent]}`}>{count}</div>
      {total !== undefined && (
        <div className="text-sm text-quotex-text mt-2">
          <span className="text-quotex-text-muted">Total: </span>
          <span className="font-semibold">${formatMoney(total)}</span>
        </div>
      )}
      {note ? <div className="text-xs text-quotex-text-muted mt-1">{note}</div> : null}
    </div>
  )
}

type InfoRowProps = {
  label: string
  value?: string | null
  mono?: boolean
}

function InfoRow({ label, value, mono = false }: InfoRowProps) {
  return (
    <div className="flex justify-between gap-4 py-2 border-b border-quotex-border last:border-0">
      <span className="text-sm text-quotex-text-muted shrink-0">{label}</span>
      <span
        className={`text-sm text-quotex-text text-right break-words ${
          mono ? 'font-mono' : ''
        }`}
      >
        {value || '—'}
      </span>
    </div>
  )
}

export default function CompanyDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const toast = useToast()
  const [company, setCompany] = useState<Company | null>(null)
  const [stats, setStats] = useState<CompanyStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      Promise.all([getCompany(Number(id)), getCompanyStats(Number(id))])
        .then(([companyRes, statsRes]) => {
          if (cancelled) return
          setCompany(companyRes.data)
          setStats(statsRes.data)
        })
        .catch((err: unknown) => {
          if (cancelled) return
          const message = companyLoadError(err)
          setError(message)
          toast.error(message)
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    })
    return () => {
      cancelled = true
    }
  }, [id, toast])

  if (loading) {
    return <AsyncState loading>{null}</AsyncState>
  }

  if (error || !company) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Company not found.'}</p>
        <Link to="/companies/" className={btnSecondary}>
          Back to Companies
        </Link>
      </div>
    )
  }

  const linkedTotal =
    (stats?.quotes.count ?? 0) +
    (stats?.sales_orders.count ?? 0) +
    (stats?.invoices.count ?? 0)

  return (
    <div className="space-y-8">
      <PageHeader
        title={company.name}
        description={`Company stats and profile information`}
        leading={
          <Link
            to="/companies/"
            className="btn btn-circle btn-ghost hover:bg-quotex-bg"
            aria-label="Back to companies"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 19l-7-7 7-7" />
            </svg>
          </Link>
        }
      >
        <div className="flex items-center gap-3">
          <button
            type="button"
            className={btnSecondary}
            onClick={() => navigate(`/companies/?edit=${company.id}`)}
          >
            <svg className="w-4 h-4 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
              />
            </svg>
            Edit
          </button>
          <button
            type="button"
            className="btn border border-quotex-error text-quotex-error hover:bg-quotex-error hover:text-quotex-surface"
            onClick={() => navigate(`/companies/?delete=${company.id}`)}
          >
            <svg className="w-4 h-4 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
              />
            </svg>
            Delete
          </button>
        </div>
      </PageHeader>

      <div className="flex items-center gap-3">
        <div className="avatar placeholder">
          <div className="bg-primary text-quotex-surface rounded-full w-16 h-16">
            {company.logo ? (
              <img src={company.logo} alt={company.name} className="rounded-full" />
            ) : (
              <span className="text-2xl font-bold">
                {company.name.charAt(0).toUpperCase()}
              </span>
            )}
          </div>
        </div>
        <div>
          {company.is_active ? (
            <div className="badge bg-quotex-success text-quotex-surface badge-lg gap-1">
              <div className="w-2 h-2 bg-quotex-surface rounded-full" />
              Active
            </div>
          ) : (
            <div className="badge bg-quotex-error text-quotex-surface badge-lg gap-1">
              <div className="w-2 h-2 bg-quotex-surface rounded-full" />
              Inactive
            </div>
          )}
          {stats?.created_at && (
            <div className="text-sm text-quotex-text-muted mt-1">
              Created {formatDate(stats.created_at, 'long')}
            </div>
          )}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Linked Documents" count={linkedTotal} accent="accent" />
        <StatCard
          label="Quotes"
          count={stats?.quotes.count ?? 0}
          total={stats?.quotes.total}
          accent="accent"
        />
        <StatCard
          label="Sales Orders"
          count={stats?.sales_orders.count ?? 0}
          total={stats?.sales_orders.total}
          accent="accent"
        />
        <StatCard
          label="Invoices"
          count={stats?.invoices.count ?? 0}
          total={stats?.invoices.total}
          note={`${stats?.invoices.paid ?? 0} paid`}
          accent="success"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2 items-start">
        <Panel header={<h2 className="font-bold text-quotex-text">Contact & Business Info</h2>}>
          <div className="p-6">
            <InfoRow label="Email" value={company.email} />
            <InfoRow label="Phone" value={company.phone} />
            <InfoRow label="Website" value={company.website} />
            <InfoRow label="Tax Code" value={company.tax_code} mono />
            <InfoRow
              label="Commercial Registration"
              value={company.commercial_registration}
              mono
            />
          </div>
        </Panel>

        <Panel header={<h2 className="font-bold text-quotex-text">Address & Additional Info</h2>}>
          <div className="p-6">
            <InfoRow
              label="Address"
              value={
                [company.street, company.building, company.area, company.city, company.post_code, company.country]
                  .filter(Boolean)
                  .join(', ') || null
              }
            />
            <InfoRow label="Add No" value={company.add_no} />
            <InfoRow label="Short Address" value={company.short_address} />
            <InfoRow label="Terms" value={company.terms} />
          </div>
        </Panel>
      </div>
    </div>
  )
}
