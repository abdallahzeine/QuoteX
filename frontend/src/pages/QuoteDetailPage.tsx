import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { acceptQuote, fetchQuote, unacceptQuote, type QuoteDetail } from '../api/quotes'
import { convertQuoteToDeliveryNote } from '../api/deliveryNotes'
import { QuoteDetailItems } from '../features/quotes/components/QuoteDetailItems'
import { QuoteParties } from '../features/quotes/components/QuoteParties'
import { quoteToPdfModel } from '../features/pdf/adapters'
import { PdfActions } from '../features/pdf/components/PdfActions'
import { QuoteProfitSummary } from '../features/quotes/components/QuoteProfitSummary'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'
import { formatDate } from '../shared/format'
import { listPath } from '../shared/listParams'
import { isAxiosError } from 'axios'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { LoadError } from '../components/ui/LoadError'
import { PageHeader } from '../components/ui/PageHeader'
import { StatusBadge } from '../components/ui/StatusBadge'
import { btnPrimary, btnSecondary } from '../components/ui/classes'

function loadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404) return 'Quote not found.'
  return apiErrorMessage(err, 'Failed to load quote.')
}

export default function QuoteDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [quote, setQuote] = useState<QuoteDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [accepting, setAccepting] = useState(false)
  const [convertOpen, setConvertOpen] = useState(false)
  const [converting, setConverting] = useState(false)
  const [convertError, setConvertError] = useState<string | null>(null)
  const toast = useToast()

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
    if (!quote) return
    setConverting(true)
    setConvertError(null)
    try {
      const res = await convertQuoteToDeliveryNote(quote.id)
      setConvertOpen(false)
      navigate(`/delivery-notes/${res.data.id}/`)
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
      <LoadError message={error ?? 'Quote not found.'}>
        <Link to={listPath('/quotes/')} className={btnSecondary}>
          Back to Quotes
        </Link>
      </LoadError>
    )
  }

  const isAccepted = quote.status === 'accepted'
  const isLocked = quote.delivery_notes.length > 0

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        title={`Quote #${quote.id}`}
        description={`Created on ${formatDate(quote.quote_date || quote.created_at, 'long')}`}
        leading={
          <Link to={listPath('/quotes/')} className={btnSecondary}>
            Back to Quotes
          </Link>
        }
      >
        <StatusBadge
          label={isAccepted ? 'Accepted' : 'Active'}
          tone={isAccepted ? 'success' : 'info'}
        />
        {quote.delivery_notes.map((dn) => (
          <Link
            key={dn.id}
            to={`/delivery-notes/${dn.id}/`}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border hover:text-primary"
          >
            {dn.delivery_number} →
          </Link>
        ))}
        <PdfActions
          key={quote.id}
          documentType="quote"
          title={`Quote #${quote.id}`}
          toModel={() => quoteToPdfModel(quote)}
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
        <Link to={`/quotes/add/?duplicate=${quote.id}`} className={btnSecondary}>
          Duplicate
        </Link>
        {!isLocked ? (
          <button
            type="button"
            onClick={() => {
              setConvertError(null)
              setConvertOpen(true)
            }}
            className={btnSecondary}
          >
            Convert to Delivery Note
          </button>
        ) : null}
        {isLocked ? (
          <button
            type="button"
            disabled
            title="Delete the delivery note first to unlock editing."
            className={btnSecondary}
          >
            Edit Quote
          </button>
        ) : (
          <Link
            to={`/quotes/${quote.id}/edit/`}
            className={btnPrimary}
          >
            Edit Quote
          </Link>
        )}
      </PageHeader>

      {isLocked ? (
        <div
          role="status"
          className="bg-quotex-bg/60 border border-quotex-border rounded-xl px-4 py-3 text-sm text-quotex-text-muted"
        >
          This quote is locked for editing because it has a delivery note. Delete the delivery note
          first to unlock it.
        </div>
      ) : null}

      <QuoteParties quote={quote} />
      <QuoteDetailItems quote={quote} />
      <QuoteProfitSummary quote={quote} />

      <ConfirmDialog
        open={convertOpen}
        title="Convert to Delivery Note"
        confirmLabel="Convert to Delivery Note"
        busy={converting}
        error={convertError}
        onConfirm={() => void onConvert()}
        onCancel={() => setConvertOpen(false)}
      >
        <p>Create a delivery note from this quote? Items are copied straight from the quote.</p>
      </ConfirmDialog>
    </div>
  )
}
