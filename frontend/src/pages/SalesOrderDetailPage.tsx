import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { createDeliveryNote } from '../api/deliveryNotes'
import { createInvoiceFromSalesOrder } from '../api/invoices'
import {
  fetchSalesOrder,
  fulfillSalesOrder,
  revertSalesOrderToQuote,
  unfulfillSalesOrder,
  type SalesOrderDetail,
} from '../api/salesOrders'
import { SalesOrderDetailItems } from '../features/sales-orders/components/SalesOrderDetailItems'
import { SalesOrderParties } from '../features/sales-orders/components/SalesOrderParties'
import { SalesOrderPrintDocument } from '../features/sales-orders/components/SalesOrderPrintDocument'
import { SalesOrderStatusBadge } from '../features/sales-orders/components/SalesOrderStatusBadge'
import { PrintButton } from '../features/print/components/PrintButton'
import { PrintPortal } from '../features/print/components/PrintPortal'
import { useCompany } from '../features/print/hooks/useCompany'
import { usePrintConfig } from '../features/print/hooks/usePrintConfig'
import '../features/print/print.css'
import { apiErrorMessage } from '../shared/apiError'
import { formatDate } from '../shared/format'
import { isAxiosError } from 'axios'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { btnPrimary, btnSecondary } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
function loadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404) return 'Sales order not found.'
  return apiErrorMessage(err, 'Failed to load sales order.')
}

export default function SalesOrderDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [order, setOrder] = useState<SalesOrderDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [fulfilling, setFulfilling] = useState(false)
  const [creating, setCreating] = useState(false)
  const [creatingInvoice, setCreatingInvoice] = useState(false)
  const [revertOpen, setRevertOpen] = useState(false)
  const [reverting, setReverting] = useState(false)
  const [revertError, setRevertError] = useState<string | null>(null)
  const toast = useToast()
  const { company, loading: companyLoading } = useCompany(order?.company?.id ?? null)
  const { config, loading: configLoading } = usePrintConfig('sales_order')

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      fetchSalesOrder(Number(id))
        .then((res) => {
          if (!cancelled) setOrder(res.data)
        })
        .catch((err: unknown) => {
          if (!cancelled) {
            const message = loadError(err)
            setError(message)
            toast.error(message)
          }
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    })
    return () => {
      cancelled = true
    }
  }, [id, toast])

  async function onFulfill() {
    if (!order) return
    setFulfilling(true)
    try {
      const res = await fulfillSalesOrder(order.id)
      setOrder(res.data)
      toast.success('Sales order marked as fulfilled.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to mark sales order as fulfilled.'))
    } finally {
      setFulfilling(false)
    }
  }

  async function onUnfulfill() {
    if (!order) return
    setFulfilling(true)
    try {
      const res = await unfulfillSalesOrder(order.id)
      setOrder(res.data)
      toast.success('Sales order marked as confirmed again.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to mark sales order as confirmed.'))
    } finally {
      setFulfilling(false)
    }
  }

  async function onRevert() {
    if (!order) return
    setReverting(true)
    setRevertError(null)
    try {
      await revertSalesOrderToQuote(order.id)
      setRevertOpen(false)
      navigate(`/quotes/${order.quote.id}/`)
      toast.success('Sales order reverted to quote.')
    } catch (err) {
      setRevertError(apiErrorMessage(err, 'Failed to revert sales order.'))
    } finally {
      setReverting(false)
    }
  }

  async function onCreateDeliveryNote() {
    if (!order) return
    setCreating(true)
    try {
      const res = await createDeliveryNote(order.id)
      navigate(`/delivery-notes/${res.data.id}/`)
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to create delivery note.'))
    } finally {
      setCreating(false)
    }
  }

  async function onCreateInvoice() {
    if (!order) return
    setCreatingInvoice(true)
    try {
      const res = await createInvoiceFromSalesOrder(order.id)
      navigate(`/invoices/${res.data.id}/`)
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to create invoice.'))
    } finally {
      setCreatingInvoice(false)
    }
  }

  if (loading) {
    return (
      <div className="py-12 text-center" role="status" aria-label="Loading">
        <span className="loading loading-spinner loading-md text-primary" aria-hidden />
      </div>
    )
  }

  if (error || !order) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Sales order not found.'}</p>
        <Link to="/sales-orders/" className={btnSecondary}>
          Back to Sales Orders
        </Link>
      </div>
    )
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        title={`Sales Order ${order.order_number}`}
        description={`Created on ${formatDate(order.created_at, 'long')}`}
        leading={
          <Link to="/sales-orders/" className={btnSecondary}>
            Back to Sales Orders
          </Link>
        }
      >
        <SalesOrderStatusBadge status={order.status} />
        <Link
          to={`/quotes/${order.quote.id}/`}
          className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
        >
          Quote #{order.quote.id} →
        </Link>
        <PrintButton
          disabled={order === null || config === null || companyLoading}
          loading={configLoading || companyLoading}
          onClick={() => window.print()}
        />
        {order.status === 'confirmed' ? (
          <button
            type="button"
            disabled={fulfilling}
            onClick={() => void onFulfill()}
            className={btnPrimary}
          >
            {fulfilling ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              'Mark as Fulfilled'
            )}
          </button>
        ) : (
          <button
            type="button"
            disabled={fulfilling}
            onClick={() => void onUnfulfill()}
            className={btnSecondary}
          >
            {fulfilling ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              'Mark as Confirmed'
            )}
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            setRevertError(null)
            setRevertOpen(true)
          }}
          className={btnSecondary}
        >
          Revert to Quote
        </button>
        <button
          type="button"
          disabled={creating}
          onClick={() => void onCreateDeliveryNote()}
          className={btnSecondary}
        >
          {creating ? (
            <span className="loading loading-spinner loading-sm" aria-hidden />
          ) : (
            'Create Delivery Note'
          )}
        </button>
        {order.invoice ? (
          <Link
            to={`/invoices/${order.invoice.id}/`}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text border border-quotex-border hover:text-primary hover:border-primary/40"
          >
            <span className="font-mono">{order.invoice.invoice_number}</span>
            <span
              className={
                order.invoice.status === 'paid'
                  ? 'text-quotex-success'
                  : 'text-quotex-text-muted'
              }
            >
              {order.invoice.status === 'paid' ? 'Paid' : 'Unpaid'}
            </span>
          </Link>
        ) : (
          <button
            type="button"
            disabled={creatingInvoice}
            onClick={() => void onCreateInvoice()}
            className={btnSecondary}
          >
            {creatingInvoice ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              'Create Invoice'
            )}
          </button>
        )}
      </PageHeader>

      <SalesOrderParties order={order} />
      <SalesOrderDetailItems order={order} />

      <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6">
        <h3 className="text-lg font-semibold text-quotex-text mb-4">Delivery Notes</h3>
        {order.delivery_notes.length === 0 ? (
          <p className="text-sm text-quotex-text-muted">
            No delivery notes created for this sales order yet.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {order.delivery_notes.map((dn) => (
              <Link
                key={dn.id}
                to={`/delivery-notes/${dn.id}/`}
                className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text border border-quotex-border hover:text-primary hover:border-primary/40"
              >
                <span className="font-mono">{dn.delivery_number}</span>
                <span
                  className={
                    dn.status === 'delivered'
                      ? 'text-quotex-success'
                      : 'text-quotex-text-muted'
                  }
                >
                  {dn.status === 'delivered' ? 'Delivered' : 'Pending'}
                </span>
              </Link>
            ))}
          </div>
        )}
      </div>

      {config ? (
        <PrintPortal ready={order !== null && !companyLoading}>
          <SalesOrderPrintDocument order={order} company={company} config={config} />
        </PrintPortal>
      ) : null}

      <ConfirmDialog
        open={revertOpen}
        title="Revert to Quote"
        confirmLabel="Revert"
        busy={reverting}
        error={revertError}
        onConfirm={() => void onRevert()}
        onCancel={() => setRevertOpen(false)}
      >
        <p>
          Revert this sales order back to Quote #{order.quote.id}?{' '}
          {order.delivery_notes.length > 0 || order.invoice ? (
            <span className="font-semibold text-quotex-error">
              All downstream documents (invoice and {order.delivery_notes.length} delivery
              note{order.delivery_notes.length === 1 ? '' : 's'}) will be permanently
              deleted.
            </span>
          ) : (
            <span>No downstream documents will be affected.</span>
          )}
        </p>
      </ConfirmDialog>
    </div>
  )
}
