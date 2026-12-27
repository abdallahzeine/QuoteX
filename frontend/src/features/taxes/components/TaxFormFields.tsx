import type { TaxPayload } from '../../../api/taxes'
import { FormField } from '../../../components/ui/FormField'
import { inputClass, textareaClass } from '../../../components/ui/classes'
import type { FieldErrors } from '../../../shared/apiError'

type TaxFormFieldsProps = {
  form: TaxPayload
  setForm: (form: TaxPayload) => void
  formErrors: FieldErrors
  idPrefix: string
}

export function TaxFormFields({ form, setForm, formErrors, idPrefix }: TaxFormFieldsProps) {
  return (
    <div className="bg-gradient-to-r from-quotex-bg to-quotex-surface border border-quotex-border rounded-lg p-4 sm:p-6 min-w-0">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 min-w-0">
        <FormField
          label="Tax Name"
          htmlFor={`${idPrefix}-name`}
          required
          error={formErrors.name?.join(' ')}
        >
          <input
            id={`${idPrefix}-name`}
            type="text"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            className={inputClass}
            placeholder="e.g., VAT, Sales Tax, GST"
          />
        </FormField>
        <FormField
          label="Tax Rate (Decimal)"
          htmlFor={`${idPrefix}-rate`}
          required
          error={formErrors.rate?.join(' ')}
          hint="Example: 0.15 = 15%"
        >
          <input
            id={`${idPrefix}-rate`}
            type="number"
            step="0.0001"
            min="0"
            max="1"
            required
            value={form.rate}
            onChange={(e) => setForm({ ...form, rate: e.target.value })}
            className={inputClass}
            placeholder="0.15"
          />
        </FormField>
      </div>
      <FormField
        label="Description"
        htmlFor={`${idPrefix}-description`}
        error={formErrors.description?.join(' ')}
        className="mt-4"
      >
        <textarea
          id={`${idPrefix}-description`}
          rows={3}
          value={form.description || ''}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
          className={textareaClass}
          placeholder="Optional description for this tax profile"
        />
      </FormField>
      <div className="mt-4">
        <label className="flex items-center space-x-3 cursor-pointer">
          <input
            type="checkbox"
            checked={form.is_active}
            onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            className="checkbox border-primary [--chkbg:theme(colors.primary)] [--chkfg:theme(colors.quotex.surface)]"
          />
          <span className="text-quotex-text font-medium">Active Tax Profile</span>
        </label>
      </div>
    </div>
  )
}
