import { useEffect, useRef, useState } from 'react'
import { searchQuoteProducts, type QuoteProduct } from '../../../api/quotes'
import { useToast } from '../../../components/ui/ToastProvider'

type Props = {
  open: boolean
  manufacturers: string[]
  onClose: () => void
  onSelect: (product: QuoteProduct) => void
}

export default function ProductSelectModal({
  open,
  manufacturers,
  onClose,
  onSelect,
}: Props) {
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
      aria-labelledby="product-select-title"
      onClose={() => {
        if (open) onClose()
      }}
    >
      {session > 0 ? (
        <ProductSelectBody
          key={session}
          manufacturers={manufacturers}
          onRequestClose={requestClose}
          onSelect={onSelect}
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

function ProductSelectBody({
  manufacturers,
  onRequestClose,
  onSelect,
}: {
  manufacturers: string[]
  onRequestClose: () => void
  onSelect: (product: QuoteProduct) => void
}) {
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [manufacturer, setManufacturer] = useState('')
  const [fetched, setFetched] = useState<{
    key: string
    results: QuoteProduct[]
    error: string | null
  } | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const toast = useToast()

  const queryKey = `${debounced}\0${manufacturer}`
  const loading = fetched?.key !== queryKey
  const results = fetched?.key === queryKey ? fetched.results : []
  const error = fetched?.key === queryKey ? fetched.error : null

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
    searchQuoteProducts({
      search: debounced || undefined,
      manufacturer: manufacturer || undefined,
    })
      .then((res) => {
        if (!cancelled) {
          setFetched({ key: queryKey, results: res.data.results, error: null })
        }
      })
      .catch(() => {
        if (!cancelled) {
          setFetched({ key: queryKey, results: [], error: 'Failed to load products.' })
        }
      })
    return () => {
      cancelled = true
    }
  }, [queryKey, debounced, manufacturer])

  return (
    <div className="modal-box max-w-4xl w-full max-h-[min(90dvh,100%)] flex flex-col bg-quotex-surface border border-quotex-border">
      <div className="flex flex-col min-h-0 flex-1 p-2">
        <div className="flex justify-between items-center mb-6 shrink-0">
          <h3 id="product-select-title" className="text-xl font-bold text-quotex-text">
            Select a Product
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
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-4 shrink-0">
          <label className="sr-only" htmlFor="product-search">
            Search products
          </label>
          <input
            id="product-search"
            ref={inputRef}
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or model..."
            className="input input-bordered w-full sm:col-span-2 border-quotex-border bg-quotex-bg text-quotex-text focus:border-primary"
          />
          <label className="sr-only" htmlFor="product-manufacturer">
            Filter by manufacturer
          </label>
          <select
            id="product-manufacturer"
            value={manufacturer}
            onChange={(e) => setManufacturer(e.target.value)}
            className="select select-bordered w-full border-quotex-border bg-quotex-bg text-quotex-text focus:border-primary"
          >
            <option value="">All Manufacturers</option>
            {manufacturers.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-2">
          {loading ? (
            <div className="text-center py-8" role="status" aria-label="Loading">
              <span className="loading loading-spinner loading-md text-primary" aria-hidden />
            </div>
          ) : results.length === 0 ? (
            <p className="text-quotex-text-muted text-center py-8">No products found.</p>
          ) : (
            results.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  onSelect(p)
                  onRequestClose()
                }}
                className="w-full text-left p-4 rounded-lg border border-quotex-border hover:border-primary hover:bg-primary/5 transition-colors"
              >
                <div className="flex justify-between gap-4">
                  <div>
                    <div className="font-semibold text-quotex-text">{p.name}</div>
                    <div className="text-sm text-quotex-text-muted">
                      {p.model_number || '—'}
                      {p.manfacturer ? ` · ${p.manfacturer}` : ''}
                    </div>
                  </div>
                  <div className="font-semibold text-primary whitespace-nowrap">
                    ${parseFloat(p.price || '0').toFixed(2)}
                  </div>
                </div>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
