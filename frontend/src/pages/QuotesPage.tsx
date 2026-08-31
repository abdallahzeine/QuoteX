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
import { QuoteFilters } from '../features/quotes/components/QuoteFilters'
import { QuoteTable } from '../features/quotes/components/QuoteTable'
import { apiErrorMessage } from '../shared/apiError'
import { useToast } from '../components/ui/ToastProvider'

export default function QuotesPage() {
  const toast = useToast()
  const [data, setData] = useState<QuoteListResponse | null>(null)
  const [customer, setCustomer] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [applied, setApplied] = useState({ customer: '', date_from: '', date_to: '' })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<QuoteListItem | null>(null)
  const loadSeq = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    try {
      const res = await fetchQuotes({
        page,
        customer: applied.customer || undefined,
        date_from: applied.date_from || undefined,
        date_to: applied.date_to || undefined,
      })
      if (seq !== loadSeq.current) return
      setData(res.data)
    } catch (err) {
      if (seq !== loadSeq.current) return
      toast.error(apiErrorMessage(err, 'Failed to load quotes.'))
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
    setApplied({ customer, date_from: dateFrom, date_to: dateTo })
  }

  function clearFilters() {
    setCustomer('')
    setDateFrom('')
    setDateTo('')
    setPage(1)
    setApplied({ customer: '', date_from: '', date_to: '' })
  }

  async function onConfirmDelete() {
    if (!deleteTarget) return
    setBusy(true)
    try {
      await deleteQuote(deleteTarget.id)
      toast.success('Quote deleted successfully.')
      setDeleteTarget(null)
      await load()
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to delete quote.'))
    } finally {
      setBusy(false)
    }
  }

  const results = data?.results ?? []
  const hasFilters = !!(applied.customer || applied.date_from || applied.date_to)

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

      <QuoteFilters
        customer={customer}
        dateFrom={dateFrom}
        dateTo={dateTo}
        applied={applied}
        onCustomerChange={setCustomer}
        onDateFromChange={setDateFrom}
        onDateToChange={setDateTo}
        onApply={applyFilters}
        onClear={clearFilters}
      />

      <QuoteTable
        results={results}
        loading={loading}
        hasData={!!data}
        hasFilters={hasFilters}
        busy={busy}
        onDelete={setDeleteTarget}
      />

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

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Quote"
        confirmLabel="Delete Quote"
        busy={busy}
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
