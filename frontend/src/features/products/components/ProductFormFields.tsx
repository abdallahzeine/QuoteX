import { FormField } from '../../../components/ui/FormField'
import { inputClass } from '../../../components/ui/classes'
import type { ProductPayload } from '../../../api/products'
import type { FieldErrors } from '../../../shared/apiError'
import { formatPrice } from '../../../shared/format'

type ProductFormFieldsProps = {
  form: ProductPayload
  isEdit: boolean
  errors: FieldErrors
  onChange: <K extends keyof ProductPayload>(key: K, value: ProductPayload[K]) => void
}

export function ProductFormFields({ form, isEdit, errors, onChange }: ProductFormFieldsProps) {
  const errorOf = (key: string) => errors[key]?.join(' ')
  const cost = parseFloat(String(form.cost_price)) || 0
  const sell = parseFloat(String(form.selling_price)) || 0
  const profitAmount = sell - cost
  const profitMargin = cost > 0 ? (profitAmount / cost) * 100 : 0
  const profitClass = profitAmount >= 0 ? 'font-medium text-quotex-success' : 'font-medium text-quotex-error'

  return (
    <>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 min-w-0">
        <FormField label="Product Name" htmlFor="name" required error={errorOf('name')}>
          <input
            id="name"
            type="text"
            required
            value={form.name}
            onChange={(e) => onChange('name', e.target.value)}
            placeholder="Enter product name"
            className={inputClass}
          />
        </FormField>

        <FormField label="Product Type" htmlFor="product_type" error={errorOf('product_type')}>
          <input
            id="product_type"
            type="text"
            value={form.product_type}
            onChange={(e) => onChange('product_type', e.target.value)}
            placeholder="e.g., Electronics, Hardware"
            className={inputClass}
          />
        </FormField>

        <FormField label="Manufacturer" htmlFor="manfacturer" error={errorOf('manfacturer')}>
          <input
            id="manfacturer"
            type="text"
            value={form.manfacturer}
            onChange={(e) => onChange('manfacturer', e.target.value)}
            placeholder="Enter manufacturer name"
            className={inputClass}
          />
        </FormField>

        <FormField label="Model Number" htmlFor="model_number" error={errorOf('model_number')}>
          <input
            id="model_number"
            type="text"
            value={form.model_number}
            onChange={(e) => onChange('model_number', e.target.value)}
            placeholder="Enter model number"
            className={inputClass}
          />
        </FormField>

        <FormField
          label="Cost Price"
          htmlFor="cost_price"
          required
          hint="Base price without profit"
          error={errorOf('cost_price')}
        >
          <input
            id="cost_price"
            type="number"
            step="0.01"
            min="0.01"
            required
            value={form.cost_price}
            onChange={(e) => onChange('cost_price', e.target.value)}
            placeholder="0.00"
            className={inputClass}
          />
        </FormField>

        <FormField
          label="Selling Price"
          htmlFor="selling_price"
          required
          hint="Final selling price"
          error={errorOf('selling_price')}
        >
          <input
            id="selling_price"
            type="number"
            step="0.01"
            min="0.01"
            required
            value={form.selling_price}
            onChange={(e) => onChange('selling_price', e.target.value)}
            placeholder="0.00"
            className={inputClass}
          />
        </FormField>
      </div>

      <FormField label="Description" htmlFor="description" error={errorOf('description')}>
        <textarea
          id="description"
          rows={3}
          value={form.description}
          onChange={(e) => onChange('description', e.target.value)}
          placeholder="Enter product description"
          className="textarea textarea-bordered w-full border-quotex-border bg-quotex-bg text-quotex-text focus:border-primary"
        />
      </FormField>

      <div className="bg-gradient-to-r from-quotex-success/5 to-quotex-success/10 border border-quotex-success/20 rounded-lg p-4">
        <div className="space-y-1">
          <h3 className="font-bold text-quotex-text">
            {isEdit ? 'Current Profit Information' : 'Profit Analysis'}
          </h3>
          <div className="text-sm text-quotex-text-muted space-y-1">
            <div>
              • Profit Amount: <span className={profitClass}>{formatPrice(profitAmount)}</span>
            </div>
            <div>
              • Profit Margin: <span className={profitClass}>{profitMargin.toFixed(2)}%</span>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
