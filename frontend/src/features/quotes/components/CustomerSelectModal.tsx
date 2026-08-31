import { useEffect, useRef, useState } from 'react'
import { searchQuoteCustomers, type QuoteCustomer } from '../../../api/quotes'
import { useToast } from '../../../components/ui/ToastProvider'

type Props = {
  open: boolean
  onClose: () => void
  onSelect: (customer: QuoteCustomer) => void
  onCreateNew?: () => void
}

export default function CustomerSelectModal({ open, onClose, onSelect, onCreateNew }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [session, setSession] = useState(0)
  const [wasOpen, setWasOpen] = useState(open)

  if (open !== wasOpen) {
    setWasOpen(open)
    if (open) setSession((s) => s + 1)
  }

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
    <dialog
      ref={dialogRef}
      className="modal backdrop-blur-xl"
      aria-labelledby="customer-select-title"
      onClose={() => {
        if (open) onClose()
      }}
    >
      {session > 0 ? (
        <CustomerSelectBody
          key={session}
          onRequestClose={requestClose}
          onSelect={onSelect}
          onCreateNew={onCreateNew}
        />
      ) : null}
      <form method="dialog" className="modal-backdrop">
        <button type="submit" aria-label="Close dialog">
          close
        </button>
      </form>
    </dialog>
  )
}

function CustomerSelectBody({
  onRequestClose,
  onSelect,
  onCreateNew,
}: {
  onRequestClose: () => void
  onSelect: (customer: QuoteCustomer) => void
  onCreateNew?: () => void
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
          <h3 id="customer-select-title" className="text-xl font-bold text-quotex-text">
            Select a Customer
          </h3>
          <div className="flex items-center gap-2">
            {onCreateNew ? (
              <button
                type="button"
                onClick={() => {
                  onRequestClose()
                  onCreateNew()
                }}
                className="btn btn-sm bg-primary text-quotex-surface hover:bg-primary/80"
              >
                + New Customer
              </button>
            ) : null}
            <button
              type="button"
              onClick={onRequestClose}
              className="btn btn-circle btn-ghost btn-sm"
              aria-label="Close"
            >
              ✕
            </button>
          </div>
        </div>
        <div className="mb-4 shrink-0">
          <label className="sr-only" htmlFor="customer-search">
            Search customers
          </label>
          <input
            id="customer-search"
            ref={inputRef}
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or phone..."
            className="input input-bordered w-full border-quotex-border bg-quotex-bg text-quotex-text focus:border-primary"
          />
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-2">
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
                onClick={() => {
                  onSelect(c)
                  onRequestClose()
                }}
                className="w-full text-left p-4 rounded-lg border border-quotex-border hover:border-primary hover:bg-primary/5 transition-colors"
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
