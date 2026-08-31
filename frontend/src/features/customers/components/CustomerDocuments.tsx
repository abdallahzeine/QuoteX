import { useState } from 'react'
import { Link } from 'react-router-dom'
import type {
  CustomerDoc,
  CustomerProfile,
} from '../../../api/customers'
import { Panel } from '../../../components/ui/Panel'
import { StatusBadge } from '../../../components/ui/StatusBadge'
import { formatDate, formatMoney } from '../../../shared/format'

type DocKind = 'quote' | 'sales-order' | 'delivery-note' | 'invoice'

type CombinedDoc = CustomerDoc & { kind: DocKind }

const KIND_META: Record<
  DocKind,
  { label: string; route: (id: number) => string }
> = {
  quote: { label: 'Quote', route: (id) => `/quotes/${id}/` },
  'sales-order': {
    label: 'Sales Order',
    route: (id) => `/sales-orders/${id}/`,
  },
  'delivery-note': {
    label: 'Delivery Note',
    route: (id) => `/delivery-notes/${id}/`,
  },
  invoice: { label: 'Invoice', route: (id) => `/invoices/${id}/` },
}

function statusBadge(kind: DocKind, status: string) {
  if (kind === 'quote') {
    return status === 'accepted' ? (
      <StatusBadge label="Accepted" tone="success" />
    ) : (
      <StatusBadge label="Active" tone="info" />
    )
  }
  if (kind === 'sales-order') {
    return status === 'fulfilled' ? (
      <StatusBadge label="Fulfilled" tone="success" />
    ) : (
      <StatusBadge label="Confirmed" tone="info" />
    )
  }
  if (kind === 'delivery-note') {
    return status === 'delivered' ? (
      <StatusBadge label="Delivered" tone="success" />
    ) : (
      <StatusBadge label="Pending" tone="neutral" />
    )
  }
  // invoice
  return status === 'paid' ? (
    <StatusBadge label="Paid" tone="success" />
  ) : (
    <StatusBadge label="Unpaid" tone="error" />
  )
}

function docNumber(doc: CustomerDoc) {
  if (doc.number) return doc.number
  return `#${doc.id}`
}

type Filter = 'all' | DocKind

const FILTERS: { key: Filter; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'quote', label: 'Quotes' },
  { key: 'sales-order', label: 'Sales Orders' },
  { key: 'delivery-note', label: 'Delivery Notes' },
  { key: 'invoice', label: 'Invoices' },
]

export function CustomerDocuments({
  documents,
}: {
  documents: CustomerProfile['documents']
}) {
  const [filter, setFilter] = useState<Filter>('all')

  const all: CombinedDoc[] = [
    ...documents.quotes.map((d) => ({ ...d, kind: 'quote' as const })),
    ...documents.sales_orders.map((d) => ({ ...d, kind: 'sales-order' as const })),
    ...documents.delivery_notes.map((d) => ({
      ...d,
      kind: 'delivery-note' as const,
    })),
    ...documents.invoices.map((d) => ({ ...d, kind: 'invoice' as const })),
  ].sort((a, b) => {
    const da = a.date ? new Date(a.date).getTime() : 0
    const db = b.date ? new Date(b.date).getTime() : 0
    return db - da
  })

  const rows = filter === 'all' ? all : all.filter((d) => d.kind === filter)

  return (
    <Panel
      header={
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="text-lg font-semibold text-quotex-text">
            Related Documents
          </h2>
          <div className="flex flex-wrap gap-1">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                onClick={() => setFilter(f.key)}
                className={`btn btn-xs border-0 transition-colors ${
                  filter === f.key
                    ? 'bg-primary text-quotex-surface'
                    : 'bg-quotex-bg text-quotex-text-muted hover:text-primary'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>
      }
    >
      <div className="overflow-x-auto">
        <table className="table w-full">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border">
              <th className="text-quotex-text font-semibold">Type</th>
              <th className="text-quotex-text font-semibold">Reference</th>
              <th className="text-quotex-text font-semibold">Date</th>
              <th className="text-quotex-text font-semibold">Status</th>
              <th className="text-quotex-text font-semibold text-right">Total</th>
              <th className="text-quotex-text font-semibold text-right">View</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {rows.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-6 py-10 text-center">
                  <p className="text-quotex-text-muted">No documents found.</p>
                </td>
              </tr>
            ) : (
              rows.map((doc) => {
                const meta = KIND_META[doc.kind]
                return (
                  <tr
                    key={`${doc.kind}-${doc.id}`}
                    className="group hover:bg-quotex-bg/30 transition-colors"
                  >
                    <td className="px-6 py-4">
                      <span className="text-sm text-quotex-text-muted">
                        {meta.label}
                      </span>
                    </td>
                    <td className="px-6 py-4 font-medium text-quotex-text">
                      {docNumber(doc)}
                    </td>
                    <td className="px-6 py-4 text-sm text-quotex-text-muted">
                      {formatDate(doc.date, 'short')}
                    </td>
                    <td className="px-6 py-4">{statusBadge(doc.kind, doc.status)}</td>
                    <td className="px-6 py-4 text-right font-semibold text-quotex-text">
                      {doc.total !== undefined
                        ? `$${formatMoney(doc.total)}`
                        : '—'}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <Link
                        to={meta.route(doc.id)}
                        className="btn btn-xs bg-quotex-primary/10 text-quotex-primary hover:bg-quotex-primary hover:text-quotex-surface border-0 transition-all"
                      >
                        View →
                      </Link>
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}
