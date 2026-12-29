import { Link } from 'react-router-dom'
import type { Product } from '../../../api/products'
import { btnPrimary } from '../../../components/ui/classes'
import { LoadError } from '../../../components/ui/LoadError'
import { formatPrice } from '../../../shared/format'

type ProductTableProps = {
  products: Product[]
  /** Products matching the search, on all pages. */
  total: number
  error: string | null
  onRetry: () => void
  selected: Set<number>
  loading: boolean
  hasLoaded: boolean
  search: string
  busy?: boolean
  onToggleAll: (checked: boolean) => void
  onToggleOne: (id: number, checked: boolean) => void
  onDelete: (product: Product) => void
}

export function ProductTable({
  products,
  total,
  error,
  onRetry,
  selected,
  loading,
  hasLoaded,
  search,
  busy = false,
  onToggleAll,
  onToggleOne,
  onDelete,
}: ProductTableProps) {
  const allChecked = products.length > 0 && products.every((p) => selected.has(p.id))
  const someChecked = products.some((p) => selected.has(p.id))

  return (
    <>
      <div className="bg-gradient-to-r from-quotex-bg to-quotex-surface p-4 border-b border-quotex-border">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 min-w-0">
          <label className="flex items-center space-x-3 cursor-pointer shrink-0">
            <input
              type="checkbox"
              className="checkbox checkbox-primary"
              checked={allChecked}
              ref={(el) => {
                if (el) el.indeterminate = someChecked && !allChecked
              }}
              onChange={(e) => onToggleAll(e.target.checked)}
              disabled={products.length === 0}
            />
            <span className="text-sm font-medium text-quotex-text">
              Select all on this page ({products.length})
            </span>
          </label>
          <div className="flex flex-wrap items-center gap-2 text-sm text-quotex-text-muted min-w-0">
            <span className="bg-quotex-bg px-3 py-1 rounded-full shrink-0">{total} Products</span>
            {search ? (
              <span className="bg-primary/10 text-primary px-3 py-1 rounded-full max-w-full truncate">
                Search: &quot;{search}&quot;
              </span>
            ) : null}
          </div>
        </div>
      </div>

      <div className="overflow-x-auto">
        {/* Narrow padding and clamped texts: the columns fit a 1366 px window. */}
        <table className="table w-full [&_td]:px-2 [&_th]:px-2">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border whitespace-nowrap">
              <th className="w-10 text-quotex-text" />
              <th className="text-quotex-text font-semibold">Product Name</th>
              <th className="text-quotex-text font-semibold">Description</th>
              <th className="text-quotex-text font-semibold">Manufacturer</th>
              <th className="text-quotex-text font-semibold">Model</th>
              <th className="text-quotex-text font-semibold text-right">Selling price</th>
              <th className="text-quotex-text font-semibold text-right">Cost price</th>
              <th className="text-quotex-text font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {loading && !hasLoaded ? (
              <tr>
                <td colSpan={8} className="py-12 text-center" role="status" aria-label="Loading">
                  <span className="loading loading-spinner loading-md text-primary" aria-hidden />
                </td>
              </tr>
            ) : error ? (
              <tr>
                <td colSpan={8}>
                  <LoadError message={error} onRetry={onRetry} />
                </td>
              </tr>
            ) : products.length === 0 ? (
              <tr>
                <td colSpan={8} className="py-12 text-center">
                  <div className="space-y-3">
                    <h3 className="text-lg font-medium text-quotex-text">
                      {search ? 'No products found' : 'No Products Yet'}
                    </h3>
                    <p className="text-quotex-text-muted">
                      {search ? `No products match "${search}"` : 'Add your first product to get started!'}
                    </p>
                    {!search ? (
                      <Link
                        to="/products/add/"
                        className={btnPrimary}
                      >
                        Add Your First Product
                      </Link>
                    ) : null}
                  </div>
                </td>
              </tr>
            ) : (
              products.map((product) => (
                <tr key={product.id} className="group hover:bg-quotex-bg/30 transition-colors duration-200">
                  <td className="py-3">
                    <input
                      type="checkbox"
                      className="checkbox border-primary product-checkbox"
                      checked={selected.has(product.id)}
                      onChange={(e) => onToggleOne(product.id, e.target.checked)}
                      aria-label={`Select ${product.name}`}
                    />
                  </td>
                  <td className="py-3">
                    <div
                      dir="auto"
                      title={product.name}
                      className="font-semibold text-quotex-text min-w-40 max-w-[13rem] line-clamp-2 [overflow-wrap:anywhere]"
                    >
                      {product.name}
                    </div>
                  </td>
                  {/* Takes the width that is left, and gives it up first. */}
                  <td className="py-3 w-full">
                    <div
                      dir="auto"
                      title={product.description || undefined}
                      className="text-quotex-text-muted line-clamp-2 [overflow-wrap:anywhere]"
                    >
                      {product.description || '-'}
                    </div>
                  </td>
                  <td className="py-3">
                    <div
                      title={product.manfacturer || undefined}
                      className="text-quotex-text max-w-[7rem] truncate"
                    >
                      {product.manfacturer || '-'}
                    </div>
                  </td>
                  <td className="py-3">
                    <div
                      title={product.model_number || undefined}
                      className="text-quotex-text-muted font-mono max-w-[7rem] truncate"
                    >
                      {product.model_number || '-'}
                    </div>
                  </td>
                  <td className="py-3 text-right whitespace-nowrap tabular-nums text-quotex-text">
                    {formatPrice(product.selling_price)}
                  </td>
                  <td className="py-3 text-right whitespace-nowrap tabular-nums text-quotex-text-muted">
                    {formatPrice(product.cost_price)}
                  </td>
                  <td className="py-3">
                    <div className="flex items-center space-x-2">
                      <Link
                        to={`/products/${product.id}/`}
                        className="btn btn-xs bg-primary/10 text-primary hover:bg-primary hover:text-quotex-surface border-0"
                      >
                        View
                      </Link>
                      <Link
                        to={`/products/${product.id}/edit/`}
                        className="btn btn-xs bg-quotex-success/10 text-quotex-success hover:bg-quotex-success hover:text-quotex-surface border-0"
                      >
                        Edit
                      </Link>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onDelete(product)}
                        className="btn btn-xs bg-quotex-error/10 text-quotex-error hover:bg-quotex-error hover:text-quotex-surface border-0"
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </>
  )
}
