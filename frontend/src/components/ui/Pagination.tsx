type PaginationProps = {
  page: number
  numPages: number
  hasPrevious: boolean
  hasNext: boolean
  onPageChange: (page: number) => void
  startIndex?: number
  endIndex?: number
  count?: number
  /** Hide when only one page (default true). */
  hideWhenSingle?: boolean
}

function nearbyPages(page: number, numPages: number): number[] {
  const nums: number[] = []
  for (let i = 1; i <= numPages; i++) {
    if (i === page || (i > page - 3 && i < page + 3)) nums.push(i)
  }
  return nums
}

export function Pagination({
  page,
  numPages,
  hasPrevious,
  hasNext,
  onPageChange,
  startIndex,
  endIndex,
  count,
  hideWhenSingle = true,
}: PaginationProps) {
  if (hideWhenSingle && numPages <= 1) return null

  const pages = nearbyPages(page, numPages)
  const showRange =
    startIndex !== undefined && endIndex !== undefined && count !== undefined

  return (
    <div className="bg-gradient-to-r from-quotex-bg to-quotex-surface border-t border-quotex-border p-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          {showRange ? (
            <>
              <p className="text-sm text-quotex-text">
                Showing <span className="font-semibold text-primary">{startIndex}</span> to{' '}
                <span className="font-semibold text-primary">{endIndex}</span> of{' '}
                <span className="font-semibold text-primary">{count}</span> results
              </p>
              <p className="text-xs text-quotex-text-muted">
                Page {page} of {numPages}
              </p>
            </>
          ) : (
            <p className="text-sm text-quotex-text-muted">
              Page {page} of {numPages}
            </p>
          )}
        </div>

        <div className="flex items-center space-x-2" role="navigation" aria-label="Pagination">
          <button
            type="button"
            disabled={!hasPrevious}
            onClick={() => onPageChange(Math.max(1, page - 1))}
            className="btn btn-sm border border-quotex-border text-quotex-text hover:bg-quotex-bg disabled:opacity-50"
            aria-label="Previous page"
          >
            Previous
          </button>
          {pages.map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => onPageChange(n)}
              aria-label={`Page ${n}`}
              aria-current={n === page ? 'page' : undefined}
              className={
                n === page
                  ? 'btn btn-sm bg-primary text-quotex-surface shadow-lg font-semibold'
                  : 'btn btn-sm border border-quotex-border text-quotex-text hover:bg-primary/10'
              }
            >
              {n}
            </button>
          ))}
          <button
            type="button"
            disabled={!hasNext}
            onClick={() => onPageChange(page + 1)}
            className="btn btn-sm border border-quotex-border text-quotex-text hover:bg-quotex-bg disabled:opacity-50"
            aria-label="Next page"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  )
}
