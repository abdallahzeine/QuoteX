import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  fetchDeliveryNotes,
  type DeliveryNoteListResponse,
} from '../api/deliveryNotes'
import { PageHeader } from '../components/ui/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { Panel } from '../components/ui/Panel'
import { btnPrimary, btnSecondary, inputClass, selectClass } from '../components/ui/classes'
import CustomerFilterPicker from '../features/customers/components/CustomerFilterPicker'
import { DeliveryNoteStatusBadge } from '../features/delivery-notes/components/DeliveryNoteStatusBadge'
import { apiErrorMessage } from '../shared/apiError'
import { useToast } from '../components/ui/ToastProvider'
import { formatDate } from '../shared/format'

export default function DeliveryNotesPage() {
  const toast = useToast()
  const [data, setData] = useState<DeliveryNoteListResponse | null>(null)
  const [customer, setCustomer] = useState('')
  const [status, setStatus] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [applied, setApplied] = useState({ customer: '', status: '', date_from: '', date_to: '' })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const loadSeq = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    try {
      const res = await fetchDeliveryNotes({
        page,
        customer: applied.customer || undefined,
        status: applied.status || undefined,
        date_from: applied.date_from || undefined,
        date_to: applied.date_to || undefined,
      })
      if (seq !== loadSeq.current) return
      setData(res.data)
    } catch (err) {
      if (seq !== loadSeq.current) return
      toast.error(apiErrorMessage(err, 'Failed to load delivery notes.'))
      setData(null)
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [page, applied, toast])

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (!cancelled) void load()
    })
    return () => {
      cancelled = true
    }
  }, [load])

  function applyFilters() {
    setPage(1)
    setApplied({ customer, status, date_from: dateFrom, date_to: dateTo })
  }

  function clearFilters() {
    setCustomer('')
    setStatus('')
    setDateFrom('')
    setDateTo('')
    setPage(1)
    setApplied({ customer: '', status: '', date_from: '', date_to: '' })
  }

  const results = data?.results ?? []
  const hasFilters = !!(applied.customer || applied.status || applied.date_from || applied.date_to)

  return (
    <div className="space-y-8">
      <PageHeader
        title="Delivery Notes"
        description="Delivery notes generated from sales orders"
      />

      <div className="bg-quotex-surface border border-quotex-border rounded-xl shadow-lg p-6">
        <div className="flex flex-col lg:flex-row gap-4 items-stretch lg:items-end min-w-0">
          <div className="flex-1 w-full min-w-0">
            <label className="label">
              <span className="label-text text-quotex-text font-medium">Filter by Customer</span>
            </label>
            <CustomerFilterPicker value={customer} onChange={setCustomer} />
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-status">
              <span className="label-text text-quotex-text font-medium">Status</span>
            </label>
            <select
              id="filter-status"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className={selectClass}
            >
              <option value="">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="delivered">Delivered</option>
            </select>
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-from">
              <span className="label-text text-quotex-text font-medium">Date From</span>
            </label>
            <input
              id="filter-from"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className={inputClass}
            />
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-to">
              <span className="label-text text-quotex-text font-medium">Date To</span>
            </label>
            <input
              id="filter-to"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className={inputClass}
            />
          </div>
          <div className="flex gap-2 w-full lg:w-auto">
            <button
              type="button"
              onClick={applyFilters}
              className={`${btnPrimary} flex-1 lg:flex-none`}
            >
              Filter
            </button>
            <button
              type="button"
              onClick={clearFilters}
              className={`${btnSecondary} flex-1 lg:flex-none`}
            >
              Clear
            </button>
          </div>
        </div>
      </div>

      {hasFilters && (
        <div className="bg-quotex-bg/50 border border-quotex-border rounded-lg p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-quotex-text">Active Filters:</span>
            <button type="button" onClick={clearFilters} className="text-sm text-primary shrink-0">
              Clear All
            </button>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            {applied.customer && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-primary/10 text-primary border border-primary/20">
                Customer: {applied.customer}
              </span>
            )}
            {applied.status && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-primary/10 text-primary border border-primary/20">
                Status: {applied.status === 'delivered' ? 'Delivered' : 'Pending'}
              </span>
            )}
            {applied.date_from && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-secondary/10 text-secondary border border-secondary/20">
                From: {applied.date_from}
              </span>
            )}
            {applied.date_to && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-secondary/10 text-secondary border border-secondary/20">
                To: {applied.date_to}
              </span>
            )}
          </div>
        </div>
      )}

      <Panel
        header={
          <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
            <h2 className="text-lg font-semibold text-quotex-text">Delivery Note History</h2>
            <span className="bg-quotex-bg px-3 py-1 rounded-full text-sm text-quotex-text-muted shrink-0">
              {results.length} Delivery Notes
            </span>
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="table w-full">
            <thead className="bg-quotex-bg/50">
              <tr className="border-b border-quotex-border">
                <th className="text-quotex-text font-semibold">Delivery #</th>
                <th className="text-quotex-text font-semibold">Sales Order</th>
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
              ) : results.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center">
                    <div className="space-y-3">
                      <h3 className="text-lg font-medium text-quotex-text">No Delivery Notes Found</h3>
                      <p className="text-quotex-text-muted">
                        {hasFilters
                          ? 'No delivery notes match the current filters.'
                          : 'Create a delivery note from a sales order detail page.'}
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
                      {note.sales_order ? (
                        <Link
                          to={`/sales-orders/${note.sales_order.id}/`}
                          className="text-sm font-mono text-quotex-text-muted hover:text-primary"
                        >
                          {note.sales_order.order_number}
                        </Link>
                      ) : note.quote ? (
                        <Link
                          to={`/quotes/${note.quote.id}/`}
                          className="text-sm font-mono text-quotex-text-muted hover:text-primary"
                        >
                          Quote #{note.quote.id}
                        </Link>
                      ) : (
                        <span className="text-sm text-quotex-text-muted">—</span>
                      )}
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
                      <div className="flex items-center space-x-2 opacity-0 group-hover:opacity-100 focus-within:opacity-100 max-md:opacity-100 transition-opacity duration-200">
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
            onPageChange={setPage}
            startIndex={data.start_index}
            endIndex={data.end_index}
            count={data.count}
          />
        </div>
      )}
    </div>
  )
}
