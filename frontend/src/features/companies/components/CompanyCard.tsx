import type { Company } from '../../../api/companies'

function websiteLabel(url: string) {
  return url.replace(/^https?:\/\//, '')
}

type CompanyCardProps = {
  company: Company
  onEdit: (company: Company) => void
  onDelete: (company: Company) => void
  onView: (company: Company) => void
}

export function CompanyCard({ company, onEdit, onDelete, onView }: CompanyCardProps) {
  return (
    <div className="card bg-quotex-surface shadow-lg hover:shadow-xl transition-all duration-300 border border-quotex-border min-w-0">
      <div
        className="card-body p-6 min-w-0 cursor-pointer"
        onClick={() => onView(company)}
        role="link"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            onView(company)
          }
        }}
      >
        <div className="flex items-start justify-between gap-2 mb-4 min-w-0">
          <div className="flex items-center gap-3 min-w-0">
            <div className="avatar placeholder shrink-0">
              <div className="bg-primary text-quotex-surface rounded-full w-12 h-12">
                {company.logo ? (
                  <img src={company.logo} alt={company.name} className="rounded-full" />
                ) : (
                  <span className="text-xl font-bold">
                    {company.name.charAt(0).toUpperCase()}
                  </span>
                )}
              </div>
            </div>
            <div className="min-w-0">
              <h3 className="font-bold text-lg text-quotex-text leading-tight break-words">
                {company.name}
              </h3>
              {company.is_active ? (
                <div className="badge bg-quotex-success text-quotex-surface badge-sm gap-1">
                  <div className="w-2 h-2 bg-quotex-surface rounded-full" />
                  Active
                </div>
              ) : (
                <div className="badge bg-quotex-error text-quotex-surface badge-sm gap-1">
                  <div className="w-2 h-2 bg-quotex-surface rounded-full" />
                  Inactive
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="space-y-3">
          {company.email && (
            <div className="flex items-center gap-2 text-sm">
              <svg
                className="w-4 h-4 text-quotex-text-muted flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M3 8l7.89 4.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
                />
              </svg>
              <span className="text-quotex-text truncate min-w-0">{company.email}</span>
            </div>
          )}
          {company.phone && (
            <div className="flex items-center gap-2 text-sm">
              <svg
                className="w-4 h-4 text-base-content/60 flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z"
                />
              </svg>
              <span className="text-base-content/80">{company.phone}</span>
            </div>
          )}
          {(company.city || company.country) && (
            <div className="flex items-center gap-2 text-sm">
              <svg
                className="w-4 h-4 text-base-content/60 flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"
                />
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"
                />
              </svg>
              <span className="text-base-content/80">
                {[company.city, company.country].filter(Boolean).join(', ')}
              </span>
            </div>
          )}
          {company.website && (
            <div className="flex items-center gap-2 text-sm">
              <svg
                className="w-4 h-4 text-base-content/60 flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"
                />
              </svg>
              <a
                href={company.website}
                target="_blank"
                rel="noreferrer"
                className="text-primary hover:text-primary-focus transition-colors truncate min-w-0"
              >
                {websiteLabel(company.website)}
              </a>
            </div>
          )}
          {company.tax_code && (
            <div className="flex items-center gap-2 text-sm">
              <svg
                className="w-4 h-4 text-base-content/60 flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                />
              </svg>
              <span className="text-base-content/60 text-xs">Tax:</span>
              <span className="text-base-content/80 font-mono text-xs">{company.tax_code}</span>
            </div>
          )}
        </div>

        <div className="flex flex-wrap justify-between items-center gap-2 pt-4 border-t border-quotex-border">
          <div className="join">
            <button
              type="button"
              className="btn btn-sm border border-quotex-border text-quotex-text hover:bg-quotex-bg join-item"
              onClick={(e) => {
                e.stopPropagation()
                onView(company)
              }}
            >
              <svg
                className="w-4 h-4 mr-1"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"
                />
              </svg>
              Stats
            </button>
            <button
              type="button"
              className="btn btn-sm border border-quotex-border text-quotex-text hover:bg-quotex-bg join-item"
              onClick={(e) => {
                e.stopPropagation()
                onEdit(company)
              }}
            >
              <svg
                className="w-4 h-4 mr-1"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
                />
              </svg>
              Edit
            </button>
            <button
              type="button"
              className="btn btn-sm border border-quotex-error text-quotex-error hover:bg-quotex-error hover:text-quotex-surface join-item"
              onClick={(e) => {
                e.stopPropagation()
                onDelete(company)
              }}
            >
              <svg
                className="w-4 h-4 mr-1"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                />
              </svg>
              Delete
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
