import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  bulkDeleteProducts,
  deleteProduct,
  fetchProducts,
  type Product,
  type ProductListResponse,
} from '../api/products'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import { Pagination } from '../components/ui/Pagination'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { btnDanger, btnPrimary, btnSecondary, inputClass } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'
import { useListParams, useSearchBox } from '../shared/listParams'
import { ProductTable } from '../features/products/components/ProductTable'

export default function ProductsPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const toast = useToast()
  const imported = (location.state as { imported?: number } | null)?.imported
  const { get, page, update } = useListParams()
  const query = get('search')
  const [search, setSearch] = useSearchBox(query, (q) => update({ search: q }, { replace: true }), 500)
  const [data, setData] = useState<ProductListResponse | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [bulkOpen, setBulkOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const loadSeq = useRef(0)
  const [deleteTarget, setDeleteTarget] = useState<Product | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  useEffect(() => {
    if (imported == null) return
    toast.success(`Successfully imported ${imported} product${imported === 1 ? '' : 's'}.`)
    navigate(`${location.pathname}${location.search}`, { replace: true, state: null })
  }, [imported, location.pathname, location.search, navigate, toast])

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    setLoadError(null)
    try {
      const res = await fetchProducts({
        search: query || undefined,
        page,
      })
      if (seq !== loadSeq.current) return
      setData(res.data)
      setSelected(new Set())
    } catch (err) {
      if (seq !== loadSeq.current) return
      setLoadError(apiErrorMessage(err, 'Failed to load products.'))
      setData(null)
      setSelected(new Set())
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [query, page])

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (!cancelled) void load()
    })
    return () => {
      cancelled = true
    }
  }, [load])

  const results = data?.results ?? []

  function toggleAll(checked: boolean) {
    if (checked) setSelected(new Set(results.map((p) => p.id)))
    else setSelected(new Set())
  }

  function toggleOne(id: number, checked: boolean) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (checked) next.add(id)
      else next.delete(id)
      return next
    })
  }

  async function onDeleteOne() {
    if (!deleteTarget) return
    setBusy(true)
    setDeleteError(null)
    try {
      await deleteProduct(deleteTarget.id)
      toast.success('Product deleted successfully.')
      setDeleteTarget(null)
      await load()
    } catch (err) {
      setDeleteError(apiErrorMessage(err, 'Failed to delete product.'))
    } finally {
      setBusy(false)
    }
  }

  async function onBulkDelete() {
    setBulkOpen(false)
    if (selected.size === 0) return
    setBusy(true)
    try {
      const res = await bulkDeleteProducts([...selected])
      const parts: string[] = []
      if (res.data.deleted) parts.push(`Successfully deleted ${res.data.deleted} products.`)
      if (res.data.blocked) parts.push(`Could not delete ${res.data.blocked} product(s) used on quotes.`)
      toast.success(parts.join(' ') || 'No products deleted.')
      await load()
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Bulk delete failed.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-8">
      <PageHeader title="Products Catalog" description="Manage your product inventory and pricing">
        {selected.size > 0 ? (
          <button
            type="button"
            disabled={busy}
            aria-busy={busy}
            onClick={() => setBulkOpen(true)}
            className={`${btnDanger} flex items-center space-x-2`}
          >
            {busy ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              <span>Delete Selected ({selected.size})</span>
            )}
          </button>
        ) : null}
        <Link
          to="/products/import/"
          className={`${btnSecondary} shadow-lg flex items-center space-x-2`}
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2"
              d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
            />
          </svg>
          <span>Import Products</span>
        </Link>
        <Link
          to="/products/add/"
          className={`${btnPrimary} flex items-center space-x-2`}
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4" />
          </svg>
          <span>Add Product</span>
        </Link>
      </PageHeader>

      <Panel padded>
        <div className="flex flex-col lg:flex-row gap-4 items-end">
          <div className="flex-1 w-full">
            <label className="label" htmlFor="product-search">
              <span className="label-text text-quotex-text font-medium">Search Products</span>
            </label>
            <div className="relative">
              <input
                id="product-search"
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search by name, description, manufacturer, or model..."
                className={`${inputClass} pl-10`}
              />
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <svg className="h-5 w-5 text-quotex-text-muted" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth="2"
                    d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
                  />
                </svg>
              </div>
              {loading ? (
                <div className="absolute inset-y-0 right-0 pr-3 flex items-center" role="status" aria-label="Loading">
                  <span className="loading loading-spinner loading-sm text-primary" aria-hidden />
                </div>
              ) : null}
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              setSearch('')
              update({ search: '' })
            }}
            className={btnSecondary}
          >
            Clear
          </button>
        </div>
      </Panel>

      <Panel>
        <ProductTable
          products={results}
          total={data?.count ?? 0}
          error={loadError}
          onRetry={() => void load()}
          selected={selected}
          loading={loading}
          hasLoaded={Boolean(data)}
          search={query}
          busy={busy}
          onToggleAll={toggleAll}
          onToggleOne={toggleOne}
          onDelete={(product) => {
            setDeleteError(null)
            setDeleteTarget(product)
          }}
        />
      </Panel>

      {data ? (
        <Pagination
          page={data.page}
          numPages={data.num_pages}
          hasPrevious={data.has_previous}
          hasNext={data.has_next}
          onPageChange={(next) => update({ page: next })}
          startIndex={data.start_index}
          endIndex={data.end_index}
          count={data.count}
        />
      ) : null}

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Product"
        confirmLabel="Delete Product"
        busy={busy}
        error={deleteError}
        onConfirm={() => void onDeleteOne()}
        onCancel={() => setDeleteTarget(null)}
      >
        Are you sure you want to delete product &quot;{deleteTarget?.name}&quot;? This cannot be
        undone.
      </ConfirmDialog>

      <ConfirmDialog
        open={bulkOpen}
        title="Confirm Bulk Delete"
        confirmLabel="Delete Selected"
        busy={busy}
        onConfirm={() => void onBulkDelete()}
        onCancel={() => setBulkOpen(false)}
      >
        Are you sure you want to delete the {selected.size} selected products? This action cannot
        be undone.
      </ConfirmDialog>
    </div>
  )
}
