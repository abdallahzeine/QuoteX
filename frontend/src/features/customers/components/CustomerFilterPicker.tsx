import { useRef, useState, type RefObject } from 'react'
import { searchQuoteCustomers, type QuoteCustomer } from '../../../api/quotes'
import { inputClass } from '../../../components/ui/classes'
import { LoadError } from '../../../components/ui/LoadError'
import { Modal } from '../../../components/ui/Modal'
import { TruncatedNote } from '../../../components/ui/TruncatedNote'
import { useSelectorSearch } from '../../../shared/useSelectorSearch'

type Props = {
  /** Currently selected customer name. Empty string means all customers. */
  value: string
  /** `null` means all customers. */
  onChange: (customer: QuoteCustomer | null) => void
}

/**
 * A filter control that looks like the other filter fields but opens a
 * searchable customer modal (same UX as the quote-creation customer picker).
 */
export default function CustomerFilterPicker({ value, onChange }: Props) {
  const [open, setOpen] = useState(false)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  return (
    <>
      <div className="relative">
        <button
          ref={triggerRef}
          type="button"
          className={`${inputClass} flex items-center justify-between gap-2 text-left`}
          aria-haspopup="dialog"
          aria-label="Filter by customer"
          onClick={() => setOpen(true)}
        >
          <span
            className={`truncate ${value ? 'pr-8 text-quotex-text' : 'text-quotex-text-muted'}`}
          >
            {value || 'All Customers'}
          </span>
          {value ? null : (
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
        {value ? (
          <button
            type="button"
            aria-label="Clear customer filter"
            title="Clear customer filter"
            className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-0.5 text-quotex-text-muted transition-colors hover:bg-quotex-bg hover:text-quotex-error"
            onClick={() => {
              onChange(null)
              // This button disappears; keep the keyboard on the field.
              triggerRef.current?.focus()
            }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        ) : null}
      </div>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        labelledBy="customer-filter-title"
        initialFocus={inputRef}
        className="backdrop-blur-xl"
      >
        {open ? (
          <CustomerFilterBody
            inputRef={inputRef}
            value={value}
            onRequestClose={() => setOpen(false)}
            onSelect={(customer) => {
              onChange(customer)
              setOpen(false)
            }}
          />
        ) : null}
      </Modal>
    </>
  )
}

function CustomerFilterBody({
  inputRef,
  value,
  onRequestClose,
  onSelect,
}: {
  inputRef: RefObject<HTMLInputElement | null>
  value: string
  onRequestClose: () => void
  onSelect: (customer: QuoteCustomer | null) => void
}) {
  const { search, setSearch, loading, results, total, error, retry } = useSelectorSearch(
    searchQuoteCustomers,
    'Failed to load customers.',
  )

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
            onClick={() => onSelect(null)}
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
          ) : error ? (
            <LoadError message={error} onRetry={retry} />
          ) : results.length === 0 ? (
            <p className="text-quotex-text-muted text-center py-8">No customers found.</p>
          ) : (
            results.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => onSelect(c)}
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
          <TruncatedNote shown={results.length} total={total} />
        </div>
      </div>
    </div>
  )
}