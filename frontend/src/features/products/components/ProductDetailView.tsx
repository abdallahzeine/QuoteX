import { Link } from 'react-router-dom'
import { FormField } from '../../../components/ui/FormField'
import { btnSecondary } from '../../../components/ui/classes'
import { formatMoney, formatPrice } from '../../../shared/format'
import type { Product } from '../../../api/products'

type ProductDetailViewProps = {
  product: Product
}

const readOnlyClass =
  'input input-bordered w-full border-quotex-border bg-quotex-bg/50 text-quotex-text cursor-not-allowed break-words min-w-0'

export function ProductDetailView({ product }: ProductDetailViewProps) {
  return (
    <div className="p-4 sm:p-6 space-y-6 min-w-0">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 min-w-0">
        <FormField label="Product Name">
          <div className={readOnlyClass}>{product.name}</div>
        </FormField>
        <FormField label="Product Type">
          <div className={readOnlyClass}>{product.product_type || '-'}</div>
        </FormField>
        <FormField label="Manufacturer">
          <div className={readOnlyClass}>{product.manfacturer || '-'}</div>
        </FormField>
        <FormField label="Model Number">
          <div className={readOnlyClass}>{product.model_number || '-'}</div>
        </FormField>
        <FormField label="Cost Price" hint="Base price without profit">
          <div className={readOnlyClass}>{formatPrice(product.cost_price)}</div>
        </FormField>
        <FormField label="Selling Price" hint="Final selling price">
          <div className={readOnlyClass}>{formatPrice(product.selling_price)}</div>
        </FormField>
      </div>

      <FormField label="Description">
        <div className="textarea textarea-bordered w-full border-quotex-border bg-quotex-bg/50 text-quotex-text cursor-not-allowed min-h-[80px] break-words min-w-0">
          {product.description || '-'}
        </div>
      </FormField>

      <div className="bg-gradient-to-r from-quotex-success/5 to-quotex-success/10 border border-quotex-success/20 rounded-lg p-4">
        <h3 className="font-bold text-quotex-text">Profit Analysis</h3>
        <div className="text-sm text-quotex-text-muted space-y-1 mt-1">
          <div>
            • Profit Margin:{' '}
            <span className="font-medium text-quotex-success">{formatMoney(product.profit_margin)}%</span>
          </div>
          <div>
            • Profit Amount:{' '}
            <span className="font-medium text-quotex-success">{formatPrice(product.profit_amount)}</span>
          </div>
        </div>
      </div>

      <div className="bg-gradient-to-r from-primary/5 to-primary/10 border border-primary/20 rounded-lg p-4">
        <h3 className="font-bold text-quotex-text">Product ID</h3>
        <div className="text-sm text-quotex-text-muted mt-1">
          Product ID: <span className="font-medium text-primary">#{product.id}</span>
        </div>
      </div>

      <div className="flex flex-col-reverse sm:flex-row sm:justify-between sm:items-center gap-3 pt-4 border-t border-quotex-border">
        <Link to="/products/" className={btnSecondary}>
          Back to Products
        </Link>
        <Link
          to={`/products/${product.id}/edit/`}
          className="btn bg-quotex-success text-quotex-surface hover:bg-quotex-success/80 shadow-lg"
        >
          Edit Product
        </Link>
      </div>
    </div>
  )
}
