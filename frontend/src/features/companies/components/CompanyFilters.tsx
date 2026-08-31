import { inputClass, selectClass } from '../../../components/ui/classes'

type CompanyFiltersProps = {
  q: string
  statusFilter: string
  count: number
  onQChange: (value: string) => void
  onStatusFilterChange: (value: string) => void
}

export function CompanyFilters({
  q,
  statusFilter,
  count,
  onQChange,
  onStatusFilterChange,
}: CompanyFiltersProps) {
  return (
    <div className="flex flex-col lg:flex-row gap-4 items-stretch lg:items-center min-w-0">
      <div className="flex-1 w-full min-w-0">
        <div className="relative">
          <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
            <svg
              className="w-5 h-5 text-quotex-text-muted"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
              />
            </svg>
          </div>
          <input
            type="text"
            name="q"
            placeholder="Search companies by name, email, or phone..."
            className={`${inputClass} pl-10`}
            value={q}
            onChange={(e) => onQChange(e.target.value)}
          />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-4 w-full lg:w-auto">
        <div className="form-control min-w-0 flex-1 sm:flex-none">
          <select
            name="status_filter"
            className={selectClass}
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value)}
          >
            <option value="">All Companies</option>
            <option value="active">Active Only</option>
            <option value="inactive">Inactive Only</option>
          </select>
        </div>
        <div className="flex items-center gap-2 text-sm text-quotex-text-muted shrink-0">
          <span className="bg-quotex-bg px-3 py-1 rounded-full font-medium">
            {count} Companies
          </span>
        </div>
      </div>
    </div>
  )
}
