import { useCallback, useEffect, useRef, useState } from 'react'
import {
  fetchSalesOrders,
  type SalesOrderListResponse,
} from '../api/salesOrders'
import { PageHeader } from '../components/ui/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { SalesOrderFilters } from '../features/sales-orders/components/SalesOrderFilters'
import { SalesOrderTable } from '../features/sales-orders/components/SalesOrderTable'
import { apiErrorMessage } from '../shared/apiError'
import { useToast } from '../components/ui/ToastProvider'

export default function SalesOrdersPage() {
  const toast = useToast()
  const [data, setData] = useState<SalesOrderListResponse | null>(null)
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
      const res = await fetchSalesOrders({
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
      toast.error(apiErrorMessage(err, 'Failed to load sales orders.'))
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
        title="Sales Orders"
        description="Locked orders converted from accepted quotes"
      />

      <SalesOrderFilters
        customer={customer}
        status={status}
        dateFrom={dateFrom}
        dateTo={dateTo}
        applied={applied}
        onCustomerChange={setCustomer}
        onStatusChange={setStatus}
        onDateFromChange={setDateFrom}
        onDateToChange={setDateTo}
        onApply={applyFilters}
        onClear={clearFilters}
      />

      <SalesOrderTable
        results={results}
        loading={loading}
        hasData={!!data}
        hasFilters={hasFilters}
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
    </div>
  )
}
