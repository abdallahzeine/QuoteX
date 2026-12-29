import type { QuoteListItem } from '../../../api/quotes'
import { formatDate, formatPrice } from '../../../shared/format'
import { Link } from 'react-router-dom'
import { LoadError } from '../../../components/ui/LoadError'
import { Panel } from '../../../components/ui/Panel'
import { StatusBadge } from '../../../components/ui/StatusBadge'
import { btnPrimary } from '../../../components/ui/classes'

type Props = {
  results: QuoteListItem[]
  /** Quotes matching the filters, on all pages. */
  count: number
  error: string | null
  onRetry: () => void
  loading: boolean
  hasData: boolean
  hasFilters: boolean
  busy: boolean
  onDelete: (quote: QuoteListItem) => void
}

export function QuoteTable({
  results,
  count,
  error,
  onRetry,
  loading,
  hasData,
  hasFilters,
  busy,
  onDelete,
}: Props) {
  return (
    <Panel
      header={
        <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
          <h2 className="text-lg font-semibold text-quotex-text">Quote History</h2>
          <span className="bg-quotex-bg px-3 py-1 rounded-full text-sm text-quotex-text-muted shrink-0">
            {count} Quotes
          </span>
        </div>
      }
    >
      <div className="overflow-x-auto">
        <table className="table w-full">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border">
              <th className="text-quotex-text font-semibold">Quote ID</th>
              <th className="text-quotex-text font-semibold">Customer</th>
              <th className="text-quotex-text font-semibold">Date</th>
              <th className="text-quotex-text font-semibold">Amount</th>
              <th className="text-quotex-text font-semibold">Status</th>
              <th className="text-quotex-text font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {loading && !hasData ? (
              <tr>
                <td colSpan={6} className="px-6 py-12 text-center" role="status" aria-label="Loading">
                  <span className="loading loading-spinner loading-md text-primary" aria-hidden />
                </td>
              </tr>
            ) : error ? (
              <tr>
                <td colSpan={6}>
                  <LoadError message={error} onRetry={onRetry} />
                </td>
              </tr>
            ) : results.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-6 py-12 text-center">
                  <div className="space-y-3">
                    <h3 className="text-lg font-medium text-quotex-text">No Quotes Found</h3>
                    <p className="text-quotex-text-muted">
                      {hasFilters
                        ? 'No quotes match the current filters.'
                        : 'Get started by creating your first quote.'}
                    </p>
                    {!hasFilters && (
                      <Link
                        to="/quotes/add/"
                        className={btnPrimary}
                      >
                        Create Quote
                      </Link>
                    )}
                    {!hasFilters && count === 0 && (
                      <p>
                        <Link to="/settings/load-data/" className="link link-primary text-sm">
                          Have data from an older QuoteX? Load it
                        </Link>
                      </p>
                    )}
                  </div>
                </td>
              </tr>
            ) : (
              results.map((quote) => (
                <tr
                  key={quote.id}
                  className="group hover:bg-quotex-bg/30 transition-colors duration-200"
                >
                  <td className="px-6 py-4">
                    <span className="text-sm font-mono text-quotex-text-muted">#{quote.id}</span>
                  </td>
                  <td className="px-6 py-4 min-w-0">
                    <div className="font-semibold text-quotex-text max-w-[14rem] truncate">
                      {quote.customer.name}
                    </div>
                    {quote.customer.phone && (
                      <div className="text-sm text-quotex-text-muted">{quote.customer.phone}</div>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <span className="text-sm text-quotex-text-muted">
                      {formatDate(quote.quote_date)}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <span className="text-lg font-bold text-quotex-success">
                      {formatPrice(quote.total)}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <StatusBadge
                      label={quote.status === 'accepted' ? 'Accepted' : 'Active'}
                      tone={quote.status === 'accepted' ? 'success' : 'info'}
                    />
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center space-x-2">
                      <Link
                        to={`/quotes/${quote.id}/`}
                        className="btn btn-xs bg-primary/10 text-primary hover:bg-primary hover:text-quotex-surface border-0"
                      >
                        View
                      </Link>
                      <Link
                        to={`/quotes/add/?duplicate=${quote.id}`}
                        className="btn btn-xs bg-secondary/10 text-secondary hover:bg-secondary hover:text-quotex-surface border-0"
                      >
                        Duplicate
                      </Link>
                      {quote.locked ? (
                        <span className="text-xs text-quotex-text-muted">Has a delivery note</span>
                      ) : (
                        <>
                          <Link
                            to={`/quotes/${quote.id}/edit/`}
                            className="btn btn-xs bg-quotex-success/10 text-quotex-success hover:bg-quotex-success hover:text-quotex-surface border-0"
                          >
                            Edit
                          </Link>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => onDelete(quote)}
                            className="btn btn-xs bg-quotex-error/10 text-quotex-error hover:bg-quotex-error hover:text-quotex-surface border-0"
                          >
                            Delete
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}
