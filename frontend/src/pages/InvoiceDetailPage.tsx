import { useEffect, useState } from 'react'
import { isAxiosError } from 'axios'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  fetchInvoice,
  markInvoicePaid,
  markInvoiceUnpaid,
  revertInvoice,
  type InvoiceDetail,
} from '../api/invoices'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { btnPrimary, btnSecondary, inputClass } from '../components/ui/classes'
import { InvoicePrintDocument } from '../features/invoices/components/InvoicePrintDocument'
import { InvoiceStatusBadge } from '../features/invoices/components/InvoiceStatusBadge'
import { PrintButton } from '../features/print/components/PrintButton'
import { PrintPortal } from '../features/print/components/PrintPortal'
import { useCompany } from '../features/print/hooks/useCompany'
import { usePrintConfig } from '../features/print/hooks/usePrintConfig'
import '../features/print/print.css'
import { apiErrorMessage } from '../shared/apiError'
import { useToast } from '../components/ui/ToastProvider'
import { formatDate, formatMoney } from '../shared/format'

function loadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404) return 'Invoice not found.'
  return apiErrorMessage(err, 'Failed to load invoice.')
}

type DialogMode = 'paid' | 'unpaid' | null

export default function InvoiceDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const toast = useToast()
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [dialogMode, setDialogMode] = useState<DialogMode>(null)
  const [dialogBusy, setDialogBusy] = useState(false)
  const [dialogError, setDialogError] = useState<string | null>(null)
  const [paymentMethod, setPaymentMethod] = useState('')
  const [paymentReference, setPaymentReference] = useState('')
  const [revertOpen, setRevertOpen] = useState(false)
  const [reverting, setReverting] = useState(false)
  const [revertError, setRevertError] = useState<string | null>(null)
  const { company, loading: companyLoading } = useCompany(invoice?.company?.id ?? null)
  const { config, loading: configLoading } = usePrintConfig('invoice')

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      fetchInvoice(Number(id))
        .then((res) => {
          if (!cancelled) setInvoice(res.data)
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

  function openPaidDialog() {
    setDialogError(null)
    setDialogMode('paid')
  }

  function openUnpaidDialog() {
    setDialogError(null)
    setDialogMode('unpaid')
  }

  function closeDialog() {
    setDialogMode(null)
    setDialogError(null)
    setPaymentMethod('')
    setPaymentReference('')
  }

  async function onMarkPaid() {
    if (!invoice) return
    setDialogBusy(true)
    setDialogError(null)
    try {
      const res = await markInvoicePaid(invoice.id, {
        payment_method: paymentMethod || undefined,
        payment_reference: paymentReference || undefined,
      })
      setInvoice(res.data)
      closeDialog()
    } catch (err) {
      setDialogError(apiErrorMessage(err, 'Failed to mark invoice as paid.'))
    } finally {
      setDialogBusy(false)
    }
  }

  async function onMarkUnpaid() {
    if (!invoice) return
    setDialogBusy(true)
    setDialogError(null)
    try {
      const res = await markInvoiceUnpaid(invoice.id)
      setInvoice(res.data)
      closeDialog()
    } catch (err) {
      setDialogError(apiErrorMessage(err, 'Failed to mark invoice as unpaid.'))
    } finally {
      setDialogBusy(false)
    }
  }

  async function onRevert() {
    if (!invoice) return
    setReverting(true)
    setRevertError(null)
    try {
      await revertInvoice(invoice.id)
      setRevertOpen(false)
      if (invoice.sales_order) {
        navigate(`/sales-orders/${invoice.sales_order.id}/`)
      } else if (invoice.quote) {
        navigate(`/quotes/${invoice.quote.id}/`)
      } else {
        navigate('/invoices/')
      }
      toast.success('Invoice deleted.')
    } catch (err) {
      setRevertError(apiErrorMessage(err, 'Failed to delete invoice.'))
    } finally {
      setReverting(false)
    }
  }

  function confirmDialog() {
    if (dialogMode === 'paid') void onMarkPaid()
    if (dialogMode === 'unpaid') void onMarkUnpaid()
  }

  if (loading) {
    return (
      <div className="py-12 text-center" role="status" aria-label="Loading">
        <span className="loading loading-spinner loading-md text-primary" aria-hidden />
      </div>
    )
  }

  if (error || !invoice) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Invoice not found.'}</p>
        <Link to="/invoices/" className={btnSecondary}>
          Back to Invoices
        </Link>
      </div>
    )
  }

  const isPaid = invoice.status === 'paid'

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        title={`Invoice ${invoice.invoice_number}`}
        description={`Created on ${formatDate(invoice.created_at, 'long')}`}
        leading={
          <Link to="/invoices/" className={btnSecondary}>
            Back to Invoices
          </Link>
        }
      >
        <InvoiceStatusBadge status={invoice.status} />
        {invoice.sales_order ? (
          <Link
            to={`/sales-orders/${invoice.sales_order.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            {invoice.sales_order.order_number} →
          </Link>
        ) : invoice.quote ? (
          <Link
            to={`/quotes/${invoice.quote.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            Quote #{invoice.quote.id} →
          </Link>
        ) : null}
        {invoice.delivery_note ? (
          <Link
            to={`/delivery-notes/${invoice.delivery_note.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            {invoice.delivery_note.delivery_number} →
          </Link>
        ) : null}
        <PrintButton
          disabled={invoice === null || config === null || companyLoading}
          loading={configLoading || companyLoading}
          onClick={() => window.print()}
        />
        {isPaid ? (
          <button type="button" onClick={openUnpaidDialog} className={btnSecondary}>
            Mark as Unpaid
          </button>
        ) : (
          <button type="button" onClick={openPaidDialog} className={btnPrimary}>
            Mark as Paid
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
          Delete Invoice
        </button>
      </PageHeader>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6 min-w-0">
          <h3 className="text-lg font-semibold text-quotex-text mb-4">From</h3>
          {invoice.company ? (
            <div className="space-y-1 text-quotex-text-muted break-words">
              <p className="font-medium text-quotex-text">{invoice.company.name}</p>
              {invoice.company.full_address ? <p>{invoice.company.full_address}</p> : null}
              {invoice.company.email ? <p>{invoice.company.email}</p> : null}
              {invoice.company.phone ? <p>{invoice.company.phone}</p> : null}
              {invoice.company.tax_code ? <p>Tax ID: {invoice.company.tax_code}</p> : null}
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
          <h3 className="text-lg font-semibold text-quotex-text mb-4">Bill To</h3>
          <div className="space-y-1 text-quotex-text-muted break-words">
            <p className="font-medium text-quotex-text">{invoice.customer.name}</p>
            {invoice.customer.phone ? <p>{invoice.customer.phone}</p> : null}
          </div>
        </div>
      </div>

      <div className="bg-quotex-surface border border-quotex-border rounded-xl overflow-hidden">
        <div className="p-6 border-b border-quotex-border">
          <h3 className="text-lg font-semibold text-quotex-text">Invoice Items</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="table w-full">
            <thead className="bg-quotex-bg/50">
              <tr className="border-b border-quotex-border">
                <th className="text-left text-quotex-text w-16">#</th>
                <th className="text-left text-quotex-text">Product</th>
                <th className="text-left text-quotex-text">Model</th>
                <th className="text-left text-quotex-text">Manufacturer</th>
                <th className="text-right text-quotex-text">Qty</th>
                <th className="text-right text-quotex-text">Unit Price</th>
                <th className="text-right text-quotex-text">Line Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-quotex-border">
              {invoice.items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-quotex-text-muted">
                    No items on this invoice.
                  </td>
                </tr>
              ) : (
                invoice.items.map((item, index) => (
                  <tr key={item.id} className="hover:bg-quotex-bg/30">
                    <td className="px-4 py-3 text-quotex-text-muted">{index + 1}</td>
                    <td className="px-4 py-3 min-w-0">
                      <div className="font-medium text-quotex-text break-words max-w-[16rem]">
                        {item.product.name}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-quotex-text-muted">
                      {item.product.model_number || '—'}
                    </td>
                    <td className="px-4 py-3 text-quotex-text-muted">
                      {item.product.manfacturer || '—'}
                    </td>
                    <td className="px-4 py-3 text-right text-quotex-text-muted">{item.quantity}</td>
                    <td className="px-4 py-3 text-right text-quotex-text-muted">
                      ${formatMoney(item.unit_price)}
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-quotex-text">
                      ${formatMoney(item.total_price)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6">
        <h3 className="text-lg font-semibold text-quotex-text mb-4">Invoice Summary</h3>
        <div className="ml-auto w-full max-w-md space-y-3 text-sm">
          <div className="flex justify-between gap-4">
            <span className="text-quotex-text-muted">Subtotal</span>
            <span className="text-quotex-text">${formatMoney(invoice.subtotal)}</span>
          </div>
          <div className="flex justify-between gap-4">
            <span className="text-quotex-text-muted">
              Tax ({invoice.tax_display_name}) ({formatMoney(invoice.effective_tax_rate_percentage)}%)
            </span>
            <span className="text-quotex-text">${formatMoney(invoice.tax_amount)}</span>
          </div>
          <div className="flex justify-between gap-4 border-t border-quotex-border pt-3">
            <span className="font-semibold text-quotex-text">Total</span>
            <span className="font-bold text-lg text-primary">${formatMoney(invoice.total)}</span>
          </div>
        </div>
      </div>

      <div
        className={
          isPaid
            ? 'bg-quotex-success/10 border border-quotex-success/20 rounded-xl p-4'
            : 'bg-quotex-bg border border-quotex-border rounded-xl p-4'
        }
      >
        <h3 className="text-lg font-semibold text-quotex-text">Payment Status</h3>
        {isPaid ? (
          <div className="mt-2 grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
            <div>
              <div className="text-quotex-text-muted">Paid at</div>
              <div className="font-medium text-quotex-text">{formatDate(invoice.paid_at, 'long')}</div>
            </div>
            <div>
              <div className="text-quotex-text-muted">Payment method</div>
              <div className="font-medium text-quotex-text">{invoice.payment_method || '—'}</div>
            </div>
            <div>
              <div className="text-quotex-text-muted">Payment reference</div>
              <div className="font-medium text-quotex-text break-words">
                {invoice.payment_reference || '—'}
              </div>
            </div>
          </div>
        ) : (
          <p className="mt-2 text-sm text-quotex-text-muted">This invoice has not been paid.</p>
        )}
      </div>

      {config ? (
        <PrintPortal ready={invoice !== null && !companyLoading}>
          <InvoicePrintDocument invoice={invoice} company={company} config={config} />
        </PrintPortal>
      ) : null}

      <ConfirmDialog
        open={dialogMode !== null}
        title={dialogMode === 'paid' ? 'Mark as Paid' : 'Mark as Unpaid'}
        confirmLabel={dialogMode === 'paid' ? 'Mark as Paid' : 'Mark as Unpaid'}
        busy={dialogBusy}
        error={dialogError}
        onConfirm={confirmDialog}
        onCancel={closeDialog}
      >
        {dialogMode === 'paid' ? (
          <div className="space-y-4 text-left">
            <p>Record payment for invoice {invoice.invoice_number}.</p>
            <div>
              <label className="label" htmlFor="payment-method">
                <span className="label-text text-quotex-text font-medium">Payment method (optional)</span>
              </label>
              <input
                id="payment-method"
                type="text"
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value)}
                placeholder="e.g. bank transfer"
                className={inputClass}
                maxLength={50}
                autoFocus
              />
            </div>
            <div>
              <label className="label" htmlFor="payment-reference">
                <span className="label-text text-quotex-text font-medium">
                  Payment reference (optional)
                </span>
              </label>
              <input
                id="payment-reference"
                type="text"
                value={paymentReference}
                onChange={(e) => setPaymentReference(e.target.value)}
                placeholder="e.g. TX-123"
                className={inputClass}
                maxLength={100}
              />
            </div>
          </div>
        ) : (
          <p>Reset invoice {invoice.invoice_number} to unpaid status?</p>
        )}
      </ConfirmDialog>
      <ConfirmDialog
        open={revertOpen}
        title="Delete Invoice"
        confirmLabel="Delete"
        busy={reverting}
        error={revertError}
        onConfirm={() => void onRevert()}
        onCancel={() => setRevertOpen(false)}
      >
        <p>Permanently delete invoice {invoice.invoice_number}?</p>
      </ConfirmDialog>
    </div>
  )
}
