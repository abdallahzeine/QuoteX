import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  fetchDeliveryNotes,
  type DeliveryNoteListResponse,
} from '../api/deliveryNotes'
import { LoadError } from '../components/ui/LoadError'
import { PageHeader } from '../components/ui/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { Panel } from '../components/ui/Panel'
import { DocumentFilters } from '../features/documents/DocumentFilters'
import { DeliveryNoteStatusBadge } from '../features/delivery-notes/components/DeliveryNoteStatusBadge'
import { apiErrorMessage } from '../shared/apiError'
import { formatDate } from '../shared/format'
import { useListParams } from '../shared/listParams'

export default function DeliveryNotesPage() {
  const { get, page, update } = useListParams()
  const search = get('search')
  const customerId = get('customer_id')
  const customer = get('customer')
  const status = get('status')
  const dateFrom = get('date_from')
  const dateTo = get('date_to')
  const applied = {
    search,
    customer_id: customerId,
    customer,
    status,
    date_from: dateFrom,
    date_to: dateTo,
  }
  const [data, setData] = useState<DeliveryNoteListResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const loadSeq = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    setError(null)
    try {
      const res = await fetchDeliveryNotes({
        page,
        search,
        customer_id: customerId,
        status,
        date_from: dateFrom,
        date_to: dateTo,
      })
      if (seq !== loadSeq.current) return
      setData(res.data)
    } catch (err) {
      if (seq !== loadSeq.current) return
      setError(apiErrorMessage(err, 'Failed to load delivery notes.'))
      setData(null)
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [page, search, customerId, status, dateFrom, dateTo])

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (!cancelled) void load()
    })
    return () => {
      cancelled = true
    }
  }, [load])

  const results = data?.results ?? []
  const hasFilters = !!(search || customerId || status || dateFrom || dateTo)

  return (
    <div className="space-y-8">
      <PageHeader
        title="Delivery Notes"
        description="Delivery notes created from quotes"
      />

      <DocumentFilters
        applied={applied}
        searchPlaceholder="Note or quote number, customer, phone, or item name or model"
        statuses={[
          ['pending', 'Pending'],
          ['delivered', 'Delivered'],
        ]}
        onApply={(changes) => update(changes, { replace: true })}
      />

      <Panel
        header={
          <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
            <h2 className="text-lg font-semibold text-quotex-text">Delivery Note History</h2>
            <span className="bg-quotex-bg px-3 py-1 rounded-full text-sm text-quotex-text-muted shrink-0">
              {data?.count ?? 0} Delivery Notes
            </span>
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="table w-full">
            <thead className="bg-quotex-bg/50">
              <tr className="border-b border-quotex-border">
                <th className="text-quotex-text font-semibold">Delivery #</th>
                <th className="text-quotex-text font-semibold">Quote</th>
                <th className="text-quotex-text font-semibold">Customer</th>
                <th className="text-quotex-text font-semibold">Created</th>
                <th className="text-quotex-text font-semibold">Delivery Date</th>
                <th className="text-quotex-text font-semibold">Status</th>
                <th className="text-quotex-text font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-quotex-border">
              {loading && !data ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center" role="status" aria-label="Loading">
                    <span className="loading loading-spinner loading-md text-primary" aria-hidden />
                  </td>
                </tr>
              ) : error ? (
                <tr>
                  <td colSpan={7}>
                    <LoadError message={error} onRetry={() => void load()} />
                  </td>
                </tr>
              ) : results.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center">
                    <div className="space-y-3">
                      <h3 className="text-lg font-medium text-quotex-text">No Delivery Notes Found</h3>
                      <p className="text-quotex-text-muted">
                        {hasFilters
                          ? 'No delivery notes match the current filters.'
                          : 'Create a delivery note from a quote detail page.'}
                      </p>
                    </div>
                  </td>
                </tr>
              ) : (
                results.map((note) => (
                  <tr
                    key={note.id}
                    className="group hover:bg-quotex-bg/30 transition-colors duration-200"
                  >
                    <td className="px-6 py-4">
                      <Link
                        to={`/delivery-notes/${note.id}/`}
                        className="text-sm font-mono text-primary hover:underline"
                      >
                        {note.delivery_number}
                      </Link>
                    </td>
                    <td className="px-6 py-4">
                      <Link
                        to={`/quotes/${note.quote.id}/`}
                        className="text-sm font-mono text-quotex-text-muted hover:text-primary"
                      >
                        Quote #{note.quote.id}
                      </Link>
                    </td>
                    <td className="px-6 py-4 min-w-0">
                      <div className="font-semibold text-quotex-text max-w-[14rem] truncate">
                        {note.customer.name}
                      </div>
                      {note.customer.phone && (
                        <div className="text-sm text-quotex-text-muted">{note.customer.phone}</div>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <span className="text-sm text-quotex-text-muted">
                        {formatDate(note.created_at)}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <span className="text-sm text-quotex-text-muted">
                        {formatDate(note.delivery_date)}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <DeliveryNoteStatusBadge status={note.status} />
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center space-x-2">
                        <Link
                          to={`/delivery-notes/${note.id}/`}
                          className="btn btn-xs bg-primary/10 text-primary hover:bg-primary hover:text-quotex-surface border-0"
                        >
                          View
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Panel>

      {data && data.num_pages > 1 && (
        <div className="bg-gradient-to-r from-quotex-bg to-quotex-surface border border-quotex-border rounded-lg overflow-hidden">
          <Pagination
            page={data.page}
            numPages={data.num_pages}
            hasPrevious={data.has_previous}
            hasNext={data.has_next}
            onPageChange={(next) => update({ page: next })}
            startIndex={data.start_index}
            endIndex={data.end_index}
            count={data.count}
          />
        </div>
      )}
    </div>
  )
}
