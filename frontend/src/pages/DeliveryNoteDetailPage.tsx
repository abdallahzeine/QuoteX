import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  deliverDeliveryNote,
  fetchDeliveryNote,
  revertDeliveryNote,
  undeliverDeliveryNote,
  type DeliveryNoteDetail,
} from '../api/deliveryNotes'
import { deliveryNoteToPdfModel } from '../features/pdf/adapters'
import { PdfActions } from '../features/pdf/components/PdfActions'
import { DeliveryNoteStatusBadge } from '../features/delivery-notes/components/DeliveryNoteStatusBadge'
import { apiErrorMessage } from '../shared/apiError'
import { formatDate } from '../shared/format'
import { listPath } from '../shared/listParams'
import { isAxiosError } from 'axios'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { LoadError } from '../components/ui/LoadError'
import { Modal } from '../components/ui/Modal'
import { PageHeader } from '../components/ui/PageHeader'
import { ProductDescription } from '../components/ui/ProductDescription'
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
  const [showDeliverDialog, setShowDeliverDialog] = useState(false)
  const [deliverError, setDeliverError] = useState<string | null>(null)
  const [revertOpen, setRevertOpen] = useState(false)
  const [reverting, setReverting] = useState(false)
  const [revertError, setRevertError] = useState<string | null>(null)
  const toast = useToast()
  const [receivedBy, setReceivedBy] = useState('')
  const receivedByRef = useRef<HTMLInputElement>(null)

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
    setDeliverError(null)
    try {
      const res = await deliverDeliveryNote(note.id, receivedBy)
      setNote(res.data)
      setShowDeliverDialog(false)
      setReceivedBy('')
      toast.success('Delivery note marked as delivered.')
    } catch (err) {
      setDeliverError(apiErrorMessage(err, 'Failed to mark delivery note as delivered.'))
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
      navigate(`/quotes/${note.quote.id}/`)
      toast.success('Delivery note deleted.')
    } catch (err) {
      setRevertError(apiErrorMessage(err, 'Failed to delete delivery note.'))
    } finally {
      setReverting(false)
    }
  }

  function closeDeliverDialog() {
    setShowDeliverDialog(false)
    setReceivedBy('')
    setDeliverError(null)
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
      <LoadError message={error ?? 'Delivery note not found.'}>
        <Link to={listPath('/delivery-notes/')} className={btnSecondary}>
          Back to Delivery Notes
        </Link>
      </LoadError>
    )
  }

  const isDelivered = note.status === 'delivered'

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        title={`Delivery Note ${note.delivery_number}`}
        description={`Created on ${formatDate(note.created_at, 'long')}`}
        leading={
          <Link to={listPath('/delivery-notes/')} className={btnSecondary}>
            Back to Delivery Notes
          </Link>
        }
      >
        <DeliveryNoteStatusBadge status={note.status} />
        <Link
          to={`/quotes/${note.quote.id}/`}
          className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
        >
          Quote #{note.quote.id} →
        </Link>
        <PdfActions
          key={note.id}
          documentType="delivery_note"
          title={`Delivery Note ${note.delivery_number}`}
          toModel={() => deliveryNoteToPdfModel(note)}
        />
        {!isDelivered ? (
          <button
            type="button"
            onClick={() => {
              setDeliverError(null)
              setReceivedBy('')
              setShowDeliverDialog(true)
            }}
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
          disabled={isDelivered}
          title={
            isDelivered
              ? 'Mark this delivery note as pending before deleting it.'
              : undefined
          }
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
        <div className="bg-quotex-success/10 border border-quotex-success/20 rounded-xl p-4 space-y-1">
          <p className="text-sm font-medium text-quotex-success">
            Delivered on {formatDate(note.delivery_date, 'long')} — received by {note.received_by || '—'}
          </p>
          <p className="text-xs text-quotex-text-muted">
            Mark this delivery note as pending first if you need to delete it.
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
                The source quote had no company selected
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
                      <ProductDescription
                        name={item.product.name}
                        description={item.product.description}
                        className="max-w-[24rem]"
                      />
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

      <ConfirmDialog
        open={revertOpen}
        title="Delete Delivery Note"
        confirmLabel="Delete"
        busy={reverting}
        error={revertError}
        onConfirm={() => void onRevert()}
        onCancel={() => setRevertOpen(false)}
      >
        <p>Permanently delete delivery note {note.delivery_number}?</p>
      </ConfirmDialog>

      <Modal
        open={showDeliverDialog}
        onClose={closeDeliverDialog}
        busy={delivering}
        labelledBy="deliver-dialog-title"
        initialFocus={receivedByRef}
      >
        <div className="modal-box bg-quotex-surface border border-quotex-border shadow-2xl space-y-4">
          <h3 id="deliver-dialog-title" className="text-lg font-semibold text-quotex-text">
            Mark as Delivered
          </h3>
          <p className="text-sm text-quotex-text-muted">
            Confirm that delivery note {note.delivery_number} has been delivered.
          </p>
          {deliverError ? (
            <div
              role="alert"
              className="rounded-lg border border-quotex-error/40 bg-quotex-error/10 px-3 py-2 text-sm text-quotex-error"
            >
              {deliverError}
            </div>
          ) : null}
          <div>
            <label className="label" htmlFor="received-by">
              <span className="label-text text-quotex-text font-medium">Received by (optional)</span>
            </label>
            <input
              id="received-by"
              ref={receivedByRef}
              type="text"
              value={receivedBy}
              onChange={(e) => setReceivedBy(e.target.value)}
              placeholder="Recipient name…"
              className={inputClass}
              maxLength={100}
              disabled={delivering}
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
      </Modal>
    </div>
  )
}
