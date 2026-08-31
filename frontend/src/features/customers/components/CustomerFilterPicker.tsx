import { useEffect, useRef, useState } from 'react'
import { searchQuoteCustomers, type QuoteCustomer } from '../../../api/quotes'
import { inputClass } from '../../../components/ui/classes'
import { useToast } from '../../../components/ui/ToastProvider'

type Props = {
  /** Currently selected customer name. Empty string means all customers. */
  value: string
  onChange: (customerName: string) => void
  disabled?: boolean
}

/**
 * A filter control that looks like the other filter fields but opens a
 * searchable customer modal (same UX as the quote-creation customer picker).
 */
export default function CustomerFilterPicker({ value, onChange, disabled }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const el = dialogRef.current
    if (!el) return
    if (open) {
      if (!el.open) el.showModal()
    } else if (el.open) {
      el.close()
    }
  }, [open])

  function requestClose() {
    dialogRef.current?.close()
  }

  return (
    <>
      <button
        type="button"
        className={`${inputClass} flex items-center justify-between gap-2 text-left`}
        disabled={disabled}
        aria-haspopup="dialog"
        aria-label="Filter by customer"
        onClick={() => setOpen(true)}
      >
        <span className={`truncate ${value ? 'text-quotex-text' : 'text-quotex-text-muted'}`}>
          {value || 'All Customers'}
        </span>
        {value ? (
          <span
            role="button"
            tabIndex={0}
            aria-label="Clear customer filter"
            title="Clear customer filter"
            className="shrink-0 rounded-full p-0.5 text-quotex-text-muted transition-colors hover:bg-quotex-bg hover:text-quotex-error"
            onClick={(event) => {
              event.stopPropagation()
              onChange('')
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                event.stopPropagation()
                onChange('')
              }
            }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </span>
        ) : (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="size-4 shrink-0 text-quotex-text-muted"
            aria-hidden="true"
          >
            <path d="m6 9 6 6 6-6" />
          </svg>
        )}
      </button>

      <dialog
        ref={dialogRef}
        className="modal backdrop-blur-xl"
        aria-labelledby="customer-filter-title"
        onClose={() => setOpen(false)}
      >
        {open ? (
          <CustomerFilterBody
            value={value}
            onRequestClose={requestClose}
            onSelect={(name) => {
              onChange(name)
              requestClose()
            }}
          />
        ) : null}
        <form method="dialog" className="modal-backdrop">
          <button type="submit" aria-label="Close dialog">
            close
          </button>
        </form>
      </dialog>
    </>
  )
}

function CustomerFilterBody({
  value,
  onRequestClose,
  onSelect,
}: {
  value: string
  onRequestClose: () => void
  onSelect: (customerName: string) => void
}) {
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [fetched, setFetched] = useState<{
    key: string
    results: QuoteCustomer[]
    error: string | null
  } | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const toast = useToast()

  const loading = fetched?.key !== debounced
  const results = fetched?.key === debounced ? fetched.results : []
  const error = fetched?.key === debounced ? fetched.error : null

  useEffect(() => {
    if (error) toast.error(error)
  }, [error, toast])

  useEffect(() => {
    const t = setTimeout(() => setDebounced(search), 300)
    return () => clearTimeout(t)
  }, [search])

  useEffect(() => {
    const t = setTimeout(() => inputRef.current?.focus(), 50)
    return () => clearTimeout(t)
  }, [])

  useEffect(() => {
    let cancelled = false
    searchQuoteCustomers(debounced)
      .then((res) => {
        if (!cancelled) setFetched({ key: debounced, results: res.data.results, error: null })
      })
      .catch(() => {
        if (!cancelled) {
          setFetched({ key: debounced, results: [], error: 'Failed to load customers.' })
        }
      })
    return () => {
      cancelled = true
    }
  }, [debounced])

  return (
    <div className="modal-box max-w-4xl w-full max-h-[min(90dvh,100%)] flex flex-col bg-quotex-surface border border-quotex-border">
      <div className="flex flex-col min-h-0 flex-1 p-2">
        <div className="flex justify-between items-center mb-6 shrink-0 gap-2">
          <h3 id="customer-filter-title" className="text-xl font-bold text-quotex-text">
            Filter by Customer
          </h3>
          <button
            type="button"
            onClick={onRequestClose}
            className="btn btn-circle btn-ghost btn-sm"
            aria-label="Close"
          >
            ✕
          </button>
        </div>
        <div className="mb-4 shrink-0">
          <label className="sr-only" htmlFor="customer-filter-search">
            Search customers
          </label>
          <input
            id="customer-filter-search"
            ref={inputRef}
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or phone..."
            className="input input-bordered w-full border-quotex-border bg-quotex-bg text-quotex-text focus:border-primary"
          />
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-2">
          <button
            type="button"
            onClick={() => onSelect('')}
            className={`w-full text-left p-4 rounded-lg border transition-colors ${
              !value
                ? 'border-primary bg-primary/5'
                : 'border-quotex-border hover:border-primary hover:bg-primary/5'
            }`}
          >
            <div className="font-semibold text-quotex-text">All customers</div>
            <div className="text-sm text-quotex-text-muted">Remove the customer filter</div>
          </button>

          {loading ? (
            <div className="text-center py-8" role="status" aria-label="Loading">
              <span className="loading loading-spinner loading-md text-primary" aria-hidden />
            </div>
          ) : results.length === 0 ? (
            <p className="text-quotex-text-muted text-center py-8">No customers found.</p>
          ) : (
            results.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => onSelect(c.name)}
                className={`w-full text-left p-4 rounded-lg border transition-colors ${
                  value === c.name
                    ? 'border-primary bg-primary/5'
                    : 'border-quotex-border hover:border-primary hover:bg-primary/5'
                }`}
              >
                <div className="font-semibold text-quotex-text">{c.name}</div>
                {c.phone && <div className="text-sm text-quotex-text-muted">{c.phone}</div>}
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  )
}