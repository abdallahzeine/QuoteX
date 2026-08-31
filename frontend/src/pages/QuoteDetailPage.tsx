import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { fetchQuote, type QuoteDetail } from '../api/quotes'
import {
  acceptQuote,
  convertQuoteToDeliveryNote,
  convertQuoteToInvoice,
  convertQuoteToSalesOrder,
  unacceptQuote,
} from '../api/salesOrders'
import { QuoteDetailItems } from '../features/quotes/components/QuoteDetailItems'
import { QuoteParties } from '../features/quotes/components/QuoteParties'
import { QuotePrintDocument } from '../features/quotes/components/QuotePrintDocument'
import { QuoteProfitSummary } from '../features/quotes/components/QuoteProfitSummary'
import { PrintButton } from '../features/print/components/PrintButton'
import { PrintPortal } from '../features/print/components/PrintPortal'
import { useToast } from '../components/ui/ToastProvider'
import { useCompany } from '../features/print/hooks/useCompany'
import { usePrintConfig } from '../features/print/hooks/usePrintConfig'
import '../features/print/print.css'
import { apiErrorMessage } from '../shared/apiError'
import { formatDate } from '../shared/format'
import { isAxiosError } from 'axios'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { StatusBadge } from '../components/ui/StatusBadge'
import { btnPrimary, btnSecondary } from '../components/ui/classes'

function loadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404) return 'Quote not found.'
  return apiErrorMessage(err, 'Failed to load quote.')
}

type ConvertTarget = 'sales-order' | 'delivery-note' | 'invoice' | null

const CONVERT_LABELS: Record<Exclude<ConvertTarget, null>, string> = {
  'sales-order': 'Convert to Sales Order',
  'delivery-note': 'Convert to Delivery Note',
  invoice: 'Convert to Invoice',
}

export default function QuoteDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [quote, setQuote] = useState<QuoteDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [accepting, setAccepting] = useState(false)
  const [convertOpen, setConvertOpen] = useState(false)
  const [convertTarget, setConvertTarget] = useState<ConvertTarget>(null)
  const [converting, setConverting] = useState(false)
  const [convertError, setConvertError] = useState<string | null>(null)
  const toast = useToast()
  const { company, loading: companyLoading } = useCompany(quote?.company?.id ?? null)
  const { config, loading: configLoading } = usePrintConfig('quote')

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      fetchQuote(Number(id))
        .then((res) => {
          if (!cancelled) setQuote(res.data)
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

  async function onAccept() {
    if (!quote) return
    setAccepting(true)
    try {
      const res = await acceptQuote(quote.id)
      setQuote(res.data)
      toast.success('Quote marked as accepted.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to mark quote as accepted.'))
    } finally {
      setAccepting(false)
    }
  }

  async function onUnaccept() {
    if (!quote) return
    setAccepting(true)
    try {
      const res = await unacceptQuote(quote.id)
      setQuote(res.data)
      toast.success('Quote marked as active again.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to mark quote as active.'))
    } finally {
      setAccepting(false)
    }
  }

  async function onConvert() {
    if (!quote || !convertTarget) return
    setConverting(true)
    setConvertError(null)
    try {
      if (convertTarget === 'sales-order') {
        const res = await convertQuoteToSalesOrder(quote.id)
        setConvertOpen(false)
        navigate(`/sales-orders/${res.data.id}/`)
      } else if (convertTarget === 'delivery-note') {
        const res = await convertQuoteToDeliveryNote(quote.id)
        setConvertOpen(false)
        navigate(`/delivery-notes/${res.data.id}/`)
      } else {
        const res = await convertQuoteToInvoice(quote.id)
        setConvertOpen(false)
        navigate(`/invoices/${res.data.id}/`)
      }
    } catch (err) {
      setConvertError(apiErrorMessage(err, 'Failed to convert quote.'))
    } finally {
      setConverting(false)
    }
  }

  if (loading) {
    return (
      <div className="py-12 text-center" role="status" aria-label="Loading">
        <span className="loading loading-spinner loading-md text-primary" aria-hidden />
      </div>
    )
  }

  if (error || !quote) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Quote not found.'}</p>
        <Link to="/quotes/" className={btnSecondary}>
          Back to Quotes
        </Link>
      </div>
    )
  }

  const isAccepted = quote.status === 'accepted'

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        title={`Quote #${quote.id}`}
        description={`Created on ${formatDate(quote.created_at, 'long')}`}
        leading={
          <Link to="/quotes/" className={btnSecondary}>
            Back to Quotes
          </Link>
        }
      >
        <StatusBadge
          label={isAccepted ? 'Accepted' : 'Active'}
          tone={isAccepted ? 'success' : 'info'}
        />
        {quote.sales_order ? (
          <Link
            to={`/sales-orders/${quote.sales_order.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-primary/10 text-primary border border-primary/20 hover:bg-primary/20"
          >
            Sales Order {quote.sales_order.order_number} →
          </Link>
        ) : null}
        {quote.delivery_notes.map((dn) => (
          <Link
            key={dn.id}
            to={`/delivery-notes/${dn.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            {dn.delivery_number} →
          </Link>
        ))}
        {quote.invoices.map((inv) => (
          <Link
            key={inv.id}
            to={`/invoices/${inv.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            {inv.invoice_number} →
          </Link>
        ))}
        <PrintButton
          disabled={quote === null || config === null || companyLoading}
          loading={configLoading || companyLoading}
          onClick={() => window.print()}
        />
        {!isAccepted ? (
          <button
            type="button"
            disabled={accepting}
            onClick={() => void onAccept()}
            className={btnPrimary}
          >
            {accepting ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              'Mark as Accepted'
            )}
          </button>
        ) : (
          <button
            type="button"
            disabled={accepting}
            onClick={() => void onUnaccept()}
            className={btnSecondary}
          >
            {accepting ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              'Mark as Active'
            )}
          </button>
        )}
        {!quote.sales_order ? (
          <>
            <button
              type="button"
              onClick={() => {
                setConvertError(null)
                setConvertTarget('sales-order')
                setConvertOpen(true)
              }}
              className={btnPrimary}
            >
              Convert to Sales Order
            </button>
            <button
              type="button"
              onClick={() => {
                setConvertError(null)
                setConvertTarget('delivery-note')
                setConvertOpen(true)
              }}
              className={btnSecondary}
            >
              Convert to Delivery Note
            </button>
            <button
              type="button"
              onClick={() => {
                setConvertError(null)
                setConvertTarget('invoice')
                setConvertOpen(true)
              }}
              className={btnSecondary}
            >
              Convert to Invoice
            </button>
          </>
        ) : null}
        <Link
          to={`/quotes/${quote.id}/edit/`}
          className={btnPrimary}
        >
          Edit Quote
        </Link>
      </PageHeader>

      <QuoteParties quote={quote} />
      <QuoteDetailItems quote={quote} />
      <QuoteProfitSummary quote={quote} />

      <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6">
        <h3 className="text-lg font-semibold text-quotex-text mb-2">Notes</h3>
        <p className="text-quotex-text-muted">
          Thank you for your business! This quote is valid for 30 days from the date of issue.
        </p>
      </div>

      <ConfirmDialog
        open={convertOpen}
        title={convertTarget ? CONVERT_LABELS[convertTarget] : 'Convert'}
        confirmLabel={convertTarget ? CONVERT_LABELS[convertTarget] : 'Convert'}
        busy={converting}
        error={convertError}
        onConfirm={() => void onConvert()}
        onCancel={() => {
          setConvertOpen(false)
          setConvertTarget(null)
        }}
      >
        {convertTarget === 'sales-order' ? (
          <p>
            Convert this quote into a sales order? Items and prices are copied onto the
            sales order.
          </p>
        ) : convertTarget === 'delivery-note' ? (
          <p>
            Create a delivery note directly from this quote? No sales order is created —
            items are copied straight from the quote.
          </p>
        ) : (
          <p>
            Create an invoice directly from this quote? No sales order is created — items
            and prices are copied straight from the quote.
          </p>
        )}
      </ConfirmDialog>

      {config ? (
        <PrintPortal ready={quote !== null && !companyLoading}>
          <QuotePrintDocument quote={quote} company={company} config={config} />
        </PrintPortal>
      ) : null}
    </div>
  )
}
