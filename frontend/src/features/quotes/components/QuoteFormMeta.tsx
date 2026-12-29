import type { QuoteFormOptions } from '../../../api/quotes'
import { openOnKey } from '../../../components/ui/openOnKey'
import { inputClass, selectClass } from '../../../components/ui/classes'

type CompanyOption = { id: number; name: string; city: string }
type TaxOption = { id: number; name: string; percentage: number }

const noteClass =
  'mt-2 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-quotex-text'

type Props = {
  customerLabel: string
  taxProfileId: string
  companyId: string
  options: QuoteFormOptions | null
  companyFallback?: CompanyOption | null
  taxFallback?: TaxOption | null
  taxRateWarning?: string | null
  companyNote?: string | null
  taxNote?: string | null
  onCustomerClick: () => void
  onTaxProfileChange: (value: string) => void
  onCompanyChange: (value: string) => void
  onCreateCustomer: () => void
  onCreateTax: () => void
  onCreateCompany: () => void
}

export function QuoteFormMeta({
  customerLabel,
  taxProfileId,
  companyId,
  options,
  companyFallback = null,
  taxFallback = null,
  taxRateWarning = null,
  companyNote = null,
  taxNote = null,
  onCustomerClick,
  onTaxProfileChange,
  onCompanyChange,
  onCreateCustomer,
  onCreateTax,
  onCreateCompany,
}: Props) {
  const taxProfiles = options?.tax_profiles ?? []
  const companies = options?.companies ?? []
  const showTaxFallback =
    taxFallback !== null && !taxProfiles.some((t) => t.id === taxFallback.id)
  const showCompanyFallback =
    companyFallback !== null && !companies.some((c) => c.id === companyFallback.id)

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 min-w-0">
      <div className="bg-quotex-bg/30 border border-quotex-border rounded-lg p-4 sm:p-6 min-w-0">
        <div className="flex items-center justify-between mb-4 gap-2">
          <h3 className="text-lg font-semibold text-quotex-text">Customer</h3>
          <button
            type="button"
            onClick={onCreateCustomer}
            className="btn btn-sm btn-ghost text-primary"
          >
            + New
          </button>
        </div>
        <label className="label" htmlFor="customerName">
          <span className="label-text font-medium text-quotex-text">
            Select Customer <span className="text-error">*</span>
          </span>
        </label>
        <input
          id="customerName"
          type="text"
          readOnly
          value={customerLabel}
          placeholder="Select a customer"
          onClick={onCustomerClick}
          onKeyDown={openOnKey(onCustomerClick)}
          aria-haspopup="dialog"
          className={`${inputClass} cursor-pointer`}
        />
      </div>

      <div className="bg-quotex-bg/30 border border-quotex-border rounded-lg p-4 sm:p-6 min-w-0">
        <div className="flex items-center justify-between mb-4 gap-2">
          <h3 className="text-lg font-semibold text-quotex-text">Tax Profile</h3>
          <button type="button" onClick={onCreateTax} className="btn btn-sm btn-ghost text-primary">
            + New
          </button>
        </div>
        <label className="label" htmlFor="taxProfile">
          <span className="label-text font-medium text-quotex-text">Select Tax Profile</span>
        </label>
        <select
          id="taxProfile"
          value={taxProfileId}
          onChange={(e) => onTaxProfileChange(e.target.value)}
          className={selectClass}
        >
          <option value="">No Tax (0%)</option>
          {showTaxFallback ? (
            <option value={taxFallback.id}>
              {taxFallback.name} ({taxFallback.percentage}%) (paused)
            </option>
          ) : null}
          {taxProfiles.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} ({t.percentage}%)
            </option>
          ))}
        </select>
        {taxRateWarning ? (
          <div role="alert" className={noteClass}>
            {taxRateWarning}
          </div>
        ) : taxNote ? (
          <div role="alert" className={noteClass}>
            {taxNote}
          </div>
        ) : taxProfileId === '' && taxProfiles.length > 0 ? (
          <div role="status" className={noteClass}>
            This quote has no tax. Choose a tax profile if it should have one.
          </div>
        ) : (
          <div className="label">
            <span className="label-text-alt text-quotex-text-muted">
              Choose a predefined tax profile or select &quot;No Tax&quot; for 0% tax rate
            </span>
          </div>
        )}
      </div>

      <div className="bg-quotex-bg/30 border md:col-span-2 border-quotex-border rounded-lg p-4 sm:p-6 min-w-0">
        <div className="flex items-center justify-between mb-4 gap-2">
          <h3 className="text-lg font-semibold text-quotex-text">Company</h3>
          <button
            type="button"
            onClick={onCreateCompany}
            className="btn btn-sm btn-ghost text-primary"
          >
            + New
          </button>
        </div>
        <label className="label" htmlFor="company">
          <span className="label-text font-medium text-quotex-text">
            Select Company <span className="text-error">*</span>
          </span>
        </label>
        <select
          id="company"
          value={companyId}
          onChange={(e) => onCompanyChange(e.target.value)}
          className={selectClass}
        >
          <option value="">Choose a company...</option>
          {showCompanyFallback ? (
            <option value={companyFallback.id}>
              {companyFallback.name}
              {companyFallback.city ? ` (${companyFallback.city})` : ''} (inactive)
            </option>
          ) : null}
          {companies.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
              {c.city ? ` (${c.city})` : ''}
            </option>
          ))}
        </select>
        {companyNote ? (
          <div role="alert" className={noteClass}>
            {companyNote}
          </div>
        ) : null}
      </div>
    </div>
  )
}
