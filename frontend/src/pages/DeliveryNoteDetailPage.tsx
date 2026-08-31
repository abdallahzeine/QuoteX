import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  deliverDeliveryNote,
  fetchDeliveryNote,
  revertDeliveryNote,
  undeliverDeliveryNote,
  type DeliveryNoteDetail,
} from '../api/deliveryNotes'
import { createInvoiceFromDeliveryNote } from '../api/invoices'
import { DeliveryNotePrintDocument } from '../features/delivery-notes/components/DeliveryNotePrintDocument'
import { DeliveryNoteStatusBadge } from '../features/delivery-notes/components/DeliveryNoteStatusBadge'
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
import { btnPrimary, btnSecondary, inputClass } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
function loadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404) return 'Delivery note not found.'
  return apiErrorMessage(err, 'Failed to load delivery note.')
}

export default function DeliveryNoteDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [note, setNote] = useState<DeliveryNoteDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [delivering, setDelivering] = useState(false)
  const [creatingInvoice, setCreatingInvoice] = useState(false)
  const [showDeliverDialog, setShowDeliverDialog] = useState(false)
  const [revertOpen, setRevertOpen] = useState(false)
  const [reverting, setReverting] = useState(false)
  const [revertError, setRevertError] = useState<string | null>(null)
  const toast = useToast()
  const [receivedBy, setReceivedBy] = useState('')
  const companyId = note?.company?.id ?? null
  const { company, loading: companyLoading } = useCompany(companyId)
  const { config, loading: configLoading } = usePrintConfig('delivery_note')

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      fetchDeliveryNote(Number(id))
        .then((res) => {
          if (!cancelled) setNote(res.data)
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

  async function onDeliver() {
    if (!note) return
    setDelivering(true)
    try {
      const res = await deliverDeliveryNote(note.id, receivedBy)
      setNote(res.data)
      setShowDeliverDialog(false)
      setReceivedBy('')
      toast.success('Delivery note marked as delivered.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to mark delivery note as delivered.'))
    } finally {
      setDelivering(false)
    }
  }

  async function onUndeliver() {
    if (!note) return
    setDelivering(true)
    try {
      const res = await undeliverDeliveryNote(note.id)
      setNote(res.data)
      toast.success('Delivery note marked as pending again.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to mark delivery note as pending.'))
    } finally {
      setDelivering(false)
    }
  }

  async function onRevert() {
    if (!note) return
    setReverting(true)
    setRevertError(null)
    try {
      await revertDeliveryNote(note.id)
      setRevertOpen(false)
      if (note.sales_order) {
        navigate(`/sales-orders/${note.sales_order.id}/`)
      } else if (note.quote) {
        navigate(`/quotes/${note.quote.id}/`)
      } else {
        navigate('/delivery-notes/')
      }
      toast.success('Delivery note deleted.')
    } catch (err) {
      setRevertError(apiErrorMessage(err, 'Failed to delete delivery note.'))
    } finally {
      setReverting(false)
    }
  }

  async function onCreateInvoice() {
    if (!note) return
    setCreatingInvoice(true)
    try {
      const res = await createInvoiceFromDeliveryNote(note.id)
      navigate(`/invoices/${res.data.id}/`)
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to create invoice.'))
    } finally {
      setCreatingInvoice(false)
    }
  }

  function closeDeliverDialog() {
    setShowDeliverDialog(false)
    setReceivedBy('')
  }

  if (loading) {
    return (
      <div className="py-12 text-center" role="status" aria-label="Loading">
        <span className="loading loading-spinner loading-md text-primary" aria-hidden />
      </div>
    )
  }

  if (error || !note) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Delivery note not found.'}</p>
        <Link to="/delivery-notes/" className={btnSecondary}>
          Back to Delivery Notes
        </Link>
      </div>
    )
  }

  const isDelivered = note.status === 'delivered'

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        title={`Delivery Note ${note.delivery_number}`}
        description={`Created on ${formatDate(note.created_at, 'long')}`}
        leading={
          <Link to="/delivery-notes/" className={btnSecondary}>
            Back to Delivery Notes
          </Link>
        }
      >
        <DeliveryNoteStatusBadge status={note.status} />
        {note.sales_order ? (
          <Link
            to={`/sales-orders/${note.sales_order.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            {note.sales_order.order_number} →
          </Link>
        ) : note.quote ? (
          <Link
            to={`/quotes/${note.quote.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            Quote #{note.quote.id} →
          </Link>
        ) : null}
        <PrintButton
          disabled={note === null || config === null || companyLoading}
          loading={configLoading || companyLoading}
          onClick={() => window.print()}
        />
        {note.invoices.length > 0 ? (
          note.invoices.map((invoice) => (
            <Link
              key={invoice.id}
              to={`/invoices/${invoice.id}/`}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text border border-quotex-border hover:text-primary hover:border-primary/40"
            >
              <span className="font-mono">{invoice.invoice_number}</span>
              <span className={invoice.status === 'paid' ? 'text-quotex-success' : 'text-quotex-text-muted'}>
                {invoice.status === 'paid' ? 'Paid' : 'Unpaid'}
              </span>
            </Link>
          ))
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
        {!isDelivered ? (
          <button
            type="button"
            onClick={() => setShowDeliverDialog(true)}
            className={btnPrimary}
          >
            Mark as Delivered
          </button>
        ) : (
          <button
            type="button"
            disabled={delivering}
            onClick={() => void onUndeliver()}
            className={btnSecondary}
          >
            {delivering ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              'Mark as Pending'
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
          Delete Delivery Note
        </button>
      </PageHeader>

      {isDelivered ? (
        <div className="bg-quotex-success/10 border border-quotex-success/20 rounded-xl p-4">
          <p className="text-sm font-medium text-quotex-success">
            Delivered on {formatDate(note.delivery_date, 'long')} — received by {note.received_by || '—'}
          </p>
        </div>
      ) : null}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6 min-w-0">
          <h3 className="text-lg font-semibold text-quotex-text mb-4">From</h3>
          {note.company ? (
            <div className="space-y-1 text-quotex-text-muted break-words">
              <p className="font-medium text-quotex-text">{note.company.name}</p>
              {note.company.full_address && <p>{note.company.full_address}</p>}
              {note.company.email && <p>{note.company.email}</p>}
              {note.company.phone && <p>{note.company.phone}</p>}
              {note.company.tax_code && <p>Tax ID: {note.company.tax_code}</p>}
            </div>
          ) : (
            <div>
              <p className="font-medium text-quotex-text">No Company Recorded</p>
              <p className="text-sm text-quotex-text-muted">
                The source sales order had no company selected
              </p>
            </div>
          )}
        </div>
        <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6 min-w-0">
          <h3 className="text-lg font-semibold text-quotex-text mb-4">Deliver To</h3>
          <div className="space-y-1 text-quotex-text-muted break-words">
            <p className="font-medium text-quotex-text">{note.customer.name}</p>
            {note.customer.phone && <p>{note.customer.phone}</p>}
          </div>
        </div>
      </div>

      <div className="bg-quotex-surface border border-quotex-border rounded-xl overflow-hidden">
        <div className="p-6 border-b border-quotex-border">
          <h3 className="text-lg font-semibold text-quotex-text">Delivery Items</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="table w-full">
            <thead className="bg-quotex-bg/50">
              <tr className="border-b border-quotex-border">
                <th className="text-left text-quotex-text w-16">#</th>
                <th className="text-left text-quotex-text">Item</th>
                <th className="text-left text-quotex-text">Model</th>
                <th className="text-right text-quotex-text">Qty</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-quotex-border">
              {note.items.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-8 text-center text-quotex-text-muted">
                    No items on this delivery note.
                  </td>
                </tr>
              ) : (
                note.items.map((item, index) => (
                  <tr key={item.id} className="hover:bg-quotex-bg/30">
                    <td className="px-4 py-3 text-quotex-text-muted">{index + 1}</td>
                    <td className="px-4 py-3 min-w-0">
                      <div className="font-medium text-quotex-text break-words max-w-[16rem]">
                        {item.product.name}
                      </div>
                      {item.product.manfacturer && (
                        <div className="text-sm text-quotex-text-muted">
                          {item.product.manfacturer}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-quotex-text-muted">
                      {item.product.model_number || '—'}
                    </td>
                    <td className="px-4 py-3 text-right text-quotex-text">{item.quantity}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {config ? (
        <PrintPortal ready={note !== null && !companyLoading}>
          <DeliveryNotePrintDocument note={note} company={company} config={config} />
        </PrintPortal>
      ) : null}

      <ConfirmDialog
        open={revertOpen}
        title="Delete Delivery Note"
        confirmLabel="Delete"
        busy={reverting}
        error={revertError}
        onConfirm={() => void onRevert()}
        onCancel={() => setRevertOpen(false)}
      >
        <p>
          Permanently delete delivery note {note.delivery_number}?{' '}
          {note.invoices.length > 0 ? (
            <span className="font-semibold text-quotex-error">
              The attached invoice will also be deleted.
            </span>
          ) : null}
        </p>
      </ConfirmDialog>

      {showDeliverDialog ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-quotex-surface border border-quotex-border rounded-xl shadow-2xl w-full max-w-md p-6 space-y-4">
            <h3 className="text-lg font-semibold text-quotex-text">Mark as Delivered</h3>
            <p className="text-sm text-quotex-text-muted">
              Confirm that delivery note {note.delivery_number} has been delivered.
            </p>
            <div>
              <label className="label" htmlFor="received-by">
                <span className="label-text text-quotex-text font-medium">Received by (optional)</span>
              </label>
              <input
                id="received-by"
                type="text"
                value={receivedBy}
                onChange={(e) => setReceivedBy(e.target.value)}
                placeholder="Recipient name…"
                className={inputClass}
                maxLength={100}
                autoFocus
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={closeDeliverDialog}
                className={btnSecondary}
                disabled={delivering}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void onDeliver()}
                className={btnPrimary}
                disabled={delivering}
              >
                {delivering ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  'Confirm Delivery'
                )}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}
