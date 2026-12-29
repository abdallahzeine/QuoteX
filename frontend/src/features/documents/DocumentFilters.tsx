import { btnSecondary, inputClass, selectClass } from '../../components/ui/classes'
import { useDraft, useSearchBox } from '../../shared/listParams'
import CustomerFilterPicker from '../customers/components/CustomerFilterPicker'

type DocumentListFilters = {
  search: string
  customer_id: string
  /** Name of the chosen customer, for the labels. */
  customer: string
  status: string
  date_from: string
  date_to: string
}

const NO_FILTERS: DocumentListFilters = {
  search: '',
  customer_id: '',
  customer: '',
  status: '',
  date_from: '',
  date_to: '',
}

const chip = 'inline-flex items-center px-2 py-1 rounded-full text-xs border'
const primaryChip = `${chip} bg-primary/10 text-primary border-primary/20`
const dateChip = `${chip} bg-secondary/10 text-secondary border-secondary/20`

type Props = {
  applied: DocumentListFilters
  searchPlaceholder: string
  /** Choices of the status filter: value, label. */
  statuses: [string, string][]
  onApply: (changes: Partial<DocumentListFilters>) => void
}

/** Search and filters of the quote and delivery note lists. Every change applies
 *  by itself; typed search waits for a pause. */
export function DocumentFilters({ applied, searchPlaceholder, statuses, onApply }: Props) {
  const [search, setSearch] = useSearchBox(applied.search, (q) => onApply({ search: q }), 300)
  // The fields answer at once, while the URL follows.
  const [draft, setDraft] = useDraft(applied)
  const hasFilters = !!(
    applied.search ||
    applied.customer_id ||
    applied.status ||
    applied.date_from ||
    applied.date_to
  )

  function change(changes: Partial<DocumentListFilters>) {
    setDraft({ ...draft, ...changes })
    onApply(changes)
  }

  function clear() {
    setSearch('')
    change(NO_FILTERS)
  }

  return (
    <>
      <div className="bg-quotex-surface border border-quotex-border rounded-xl shadow-lg p-6 space-y-4">
        <div>
          <label className="label" htmlFor="filter-search">
            <span className="label-text text-quotex-text font-medium">Search</span>
          </label>
          <input
            id="filter-search"
            type="search"
            dir="auto"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={searchPlaceholder}
            className={`${inputClass} w-full`}
          />
        </div>
        <div className="flex flex-col lg:flex-row gap-4 items-stretch lg:items-end min-w-0">
          <div className="flex-1 w-full min-w-0">
            <label className="label">
              <span className="label-text text-quotex-text font-medium">Filter by Customer</span>
            </label>
            <CustomerFilterPicker
              value={draft.customer}
              onChange={(chosen) =>
                change({
                  customer_id: chosen ? String(chosen.id) : '',
                  customer: chosen?.name ?? '',
                })
              }
            />
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-status">
              <span className="label-text text-quotex-text font-medium">Status</span>
            </label>
            <select
              id="filter-status"
              value={draft.status}
              onChange={(e) => change({ status: e.target.value })}
              className={selectClass}
            >
              <option value="">All Statuses</option>
              {statuses.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1 w-full min-w-0">
            <label className="label" htmlFor="filter-from">
              <span className="label-text text-quotex-text font-medium">Date From</span>
            </label>
            <input
              id="filter-from"
              type="date"
              value={draft.date_from}
              onChange={(e) => change({ date_from: e.target.value })}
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
              onChange={(e) => change({ date_to: e.target.value })}
              className={inputClass}
            />
          </div>
          <button type="button" onClick={clear} className={`${btnSecondary} w-full lg:w-auto`}>
            Clear
          </button>
        </div>
      </div>

      {hasFilters && (
        <div className="bg-quotex-bg/50 border border-quotex-border rounded-lg p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-quotex-text">Active Filters:</span>
            <button type="button" onClick={clear} className="text-sm text-primary shrink-0">
              Clear All
            </button>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            {applied.search && (
              <span className={primaryChip}>
                Search: <bdi className="ml-1 [overflow-wrap:anywhere]">{applied.search}</bdi>
              </span>
            )}
            {applied.customer && <span className={primaryChip}>Customer: {applied.customer}</span>}
            {applied.status && (
              <span className={primaryChip}>
                Status: {statuses.find(([value]) => value === applied.status)?.[1] ?? applied.status}
              </span>
            )}
            {applied.date_from && <span className={dateChip}>From: {applied.date_from}</span>}
            {applied.date_to && <span className={dateChip}>To: {applied.date_to}</span>}
          </div>
        </div>
      )}
    </>
  )
}
