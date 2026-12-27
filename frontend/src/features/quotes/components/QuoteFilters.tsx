import { btnPrimary, btnSecondary, inputClass } from '../../../components/ui/classes'
import { useDraft } from '../../../shared/listParams'
import CustomerFilterPicker from '../../customers/components/CustomerFilterPicker'

export type QuoteListFilters = {
  customer_id: string
  /** Name of the chosen customer, for the labels. */
  customer: string
  date_from: string
  date_to: string
}

const NO_FILTERS: QuoteListFilters = { customer_id: '', customer: '', date_from: '', date_to: '' }

type Props = {
  applied: QuoteListFilters
  onApply: (filters: QuoteListFilters) => void
}

export function QuoteFilters({ applied, onApply }: Props) {
  const [draft, setDraft] = useDraft(applied)
  const hasFilters = !!(applied.customer_id || applied.date_from || applied.date_to)

  function onClear() {
    setDraft(NO_FILTERS)
    onApply(NO_FILTERS)
  }

  return (
    <>
      <div className="bg-quotex-surface border border-quotex-border rounded-xl shadow-lg p-6">
        <div className="flex flex-col lg:flex-row gap-4 items-stretch lg:items-end min-w-0">
          <div className="flex-1 w-full min-w-0">
            <label className="label">
              <span className="label-text text-quotex-text font-medium">Filter by Customer</span>
            </label>
            <CustomerFilterPicker
              value={draft.customer}
              onChange={(chosen) =>
                setDraft({
                  ...draft,
                  customer_id: chosen ? String(chosen.id) : '',
                  customer: chosen?.name ?? '',
                })
              }
            />
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-from">
              <span className="label-text text-quotex-text font-medium">Date From</span>
            </label>
            <input
              id="filter-from"
              type="date"
              value={draft.date_from}
              onChange={(e) => setDraft({ ...draft, date_from: e.target.value })}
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
              value={draft.date_to}
              onChange={(e) => setDraft({ ...draft, date_to: e.target.value })}
              className={inputClass}
            />
          </div>
          <div className="flex gap-2 w-full lg:w-auto">
            <button
              type="button"
              onClick={() => onApply(draft)}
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
