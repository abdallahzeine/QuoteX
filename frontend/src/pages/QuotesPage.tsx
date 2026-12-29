import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  deleteQuote,
  fetchQuotes,
  type QuoteListItem,
  type QuoteListResponse,
} from '../api/quotes'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { btnPrimary } from '../components/ui/classes'
import { DocumentFilters } from '../features/documents/DocumentFilters'
import { QuoteTable } from '../features/quotes/components/QuoteTable'
import { apiErrorMessage } from '../shared/apiError'
import { useListParams } from '../shared/listParams'
import { useToast } from '../components/ui/ToastProvider'

export default function QuotesPage() {
  const toast = useToast()
  const { get, page, update } = useListParams()
  const search = get('search')
  const status = get('status')
  const customerId = get('customer_id')
  const dateFrom = get('date_from')
  const dateTo = get('date_to')
  const applied = {
    search,
    status,
    customer_id: customerId,
    customer: get('customer'),
    date_from: dateFrom,
    date_to: dateTo,
  }
  const [data, setData] = useState<QuoteListResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<QuoteListItem | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const loadSeq = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    setError(null)
    try {
      const res = await fetchQuotes({
        page,
        search,
        status,
        customer_id: customerId,
        date_from: dateFrom,
        date_to: dateTo,
      })
      if (seq !== loadSeq.current) return
      setData(res.data)
    } catch (err) {
      if (seq !== loadSeq.current) return
      setError(apiErrorMessage(err, 'Failed to load quotes.'))
      setData(null)
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [page, search, status, customerId, dateFrom, dateTo])

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (!cancelled) void load()
    })
    return () => {
      cancelled = true
    }
  }, [load])

  async function onConfirmDelete() {
    if (!deleteTarget) return
    setBusy(true)
    setDeleteError(null)
    try {
      await deleteQuote(deleteTarget.id)
      toast.success('Quote deleted successfully.')
      setDeleteTarget(null)
      await load()
    } catch (err) {
      setDeleteError(apiErrorMessage(err, 'Failed to delete quote.'))
    } finally {
      setBusy(false)
    }
  }

  const results = data?.results ?? []
  const hasFilters = !!(search || status || customerId || dateFrom || dateTo)

  return (
    <div className="space-y-8">
      <PageHeader title="Quotes Management" description="Create and manage client quotations">
        <Link
          to="/quotes/add/"
          className={`${btnPrimary} flex items-center space-x-2`}
        >
          <span>Create Quote</span>
        </Link>
      </PageHeader>

      <DocumentFilters
        applied={applied}
        searchPlaceholder="Quote number, customer, phone, or item name or model"
        statuses={[
          ['active', 'Active'],
          ['accepted', 'Accepted'],
        ]}
        onApply={(changes) => update(changes, { replace: true })}
      />

      <QuoteTable
        results={results}
        count={data?.count ?? 0}
        error={error}
        onRetry={() => void load()}
        loading={loading}
        hasData={!!data}
        hasFilters={hasFilters}
        busy={busy}
        onDelete={(quote) => {
          setDeleteError(null)
          setDeleteTarget(quote)
        }}
      />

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

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Quote"
        confirmLabel="Delete Quote"
        busy={busy}
        error={deleteError}
        onConfirm={() => void onConfirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      >
        {deleteTarget && (
          <p>
            Are you sure you want to delete quote for{' '}
            <span className="font-semibold text-quotex-text">{deleteTarget.customer.name}</span>?
            This action cannot be undone.
          </p>
        )}
      </ConfirmDialog>
    </div>
  )
}
