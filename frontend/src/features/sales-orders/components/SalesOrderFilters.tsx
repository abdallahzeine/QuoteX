import { btnPrimary, btnSecondary, inputClass, selectClass } from '../../../components/ui/classes'
import CustomerFilterPicker from '../../customers/components/CustomerFilterPicker'

type AppliedFilters = {
  customer: string
  status: string
  date_from: string
  date_to: string
}

type Props = {
  customer: string
  status: string
  dateFrom: string
  dateTo: string
  applied: AppliedFilters
  onCustomerChange: (value: string) => void
  onStatusChange: (value: string) => void
  onDateFromChange: (value: string) => void
  onDateToChange: (value: string) => void
  onApply: () => void
  onClear: () => void
}

export function SalesOrderFilters({
  customer,
  status,
  dateFrom,
  dateTo,
  applied,
  onCustomerChange,
  onStatusChange,
  onDateFromChange,
  onDateToChange,
  onApply,
  onClear,
}: Props) {
  const hasFilters = !!(applied.customer || applied.status || applied.date_from || applied.date_to)

  return (
    <>
      <div className="bg-quotex-surface border border-quotex-border rounded-xl shadow-lg p-6">
        <div className="flex flex-col lg:flex-row gap-4 items-stretch lg:items-end min-w-0">
          <div className="flex-1 w-full min-w-0">
            <label className="label">
              <span className="label-text text-quotex-text font-medium">Filter by Customer</span>
            </label>
            <CustomerFilterPicker value={customer} onChange={onCustomerChange} />
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-status">
              <span className="label-text text-quotex-text font-medium">Status</span>
            </label>
            <select
              id="filter-status"
              value={status}
              onChange={(e) => onStatusChange(e.target.value)}
              className={selectClass}
            >
              <option value="">All Statuses</option>
              <option value="confirmed">Confirmed</option>
              <option value="fulfilled">Fulfilled</option>
            </select>
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-from">
              <span className="label-text text-quotex-text font-medium">Date From</span>
            </label>
            <input
              id="filter-from"
              type="date"
              value={dateFrom}
              onChange={(e) => onDateFromChange(e.target.value)}
              className={inputClass}
            />
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-to">
              <span className="label-text text-quotex-text font-medium">Date To</span>
            </label>
            <input
              id="filter-to"
              type="date"
              value={dateTo}
              onChange={(e) => onDateToChange(e.target.value)}
              className={inputClass}
            />
          </div>
          <div className="flex gap-2 w-full lg:w-auto">
            <button
              type="button"
              onClick={onApply}
              className={`${btnPrimary} flex-1 lg:flex-none`}
            >
              Filter
            </button>
            <button
              type="button"
              onClick={onClear}
              className={`${btnSecondary} flex-1 lg:flex-none`}
            >
              Clear
            </button>
          </div>
        </div>
      </div>

      {hasFilters && (
        <div className="bg-quotex-bg/50 border border-quotex-border rounded-lg p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-quotex-text">Active Filters:</span>
            <button type="button" onClick={onClear} className="text-sm text-primary shrink-0">
              Clear All
            </button>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            {applied.customer && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-primary/10 text-primary border border-primary/20">
                Customer: {applied.customer}
              </span>
            )}
            {applied.status && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-primary/10 text-primary border border-primary/20">
                Status: {applied.status === 'fulfilled' ? 'Fulfilled' : 'Confirmed'}
              </span>
            )}
            {applied.date_from && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-secondary/10 text-secondary border border-secondary/20">
                From: {applied.date_from}
              </span>
            )}
            {applied.date_to && (
              <span className="inline-flex items-center px-2 py-1 rounded-full text-xs bg-secondary/10 text-secondary border border-secondary/20">
                To: {applied.date_to}
              </span>
            )}
          </div>
        </div>
      )}
    </>
  )
}
