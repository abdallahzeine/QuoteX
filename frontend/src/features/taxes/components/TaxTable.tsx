import type { Tax } from '../../../api/taxes'
import { AsyncState } from '../../../components/ui/AsyncState'
import { btnPrimary } from '../../../components/ui/classes'
import { formatDate } from '../../../shared/format'

type TaxTableProps = {
  taxes: Tax[]
  loading: boolean
  error: string | null
  q: string
  busyId: number | null
  onRetry: () => void
  onAdd: () => void
  onEdit: (tax: Tax) => void
  onToggle: (tax: Tax) => void
  onDelete: (tax: Tax) => void
}

export function TaxTable({
  taxes,
  loading,
  error,
  q,
  busyId,
  onRetry,
  onAdd,
  onEdit,
  onToggle,
  onDelete,
}: TaxTableProps) {
  return (
    <div className="overflow-x-auto">
      <AsyncState
        loading={loading}
        error={error}
        empty={!loading && !error && taxes.length === 0}
        onRetry={onRetry}
        emptyContent={
          <div className="space-y-4">
            <div className="w-16 h-16 bg-gradient-to-br from-primary/10 to-primary/20 rounded-full flex items-center justify-center mx-auto">
              <svg
                className="w-8 h-8 text-primary"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z"
                />
              </svg>
            </div>
            <div>
              <h3 className="text-lg font-medium text-quotex-text">No Tax Profiles Yet</h3>
              <p className="text-quotex-text-muted">
                {q ? 'No profiles match your search.' : 'Add your first tax profile to get started!'}
              </p>
            </div>
            {!q && (
              <button
                type="button"
                onClick={onAdd}
                className={btnPrimary}
              >
                Add Your First Tax Profile
              </button>
            )}
          </div>
        }
      >
        <table className="table w-full">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border">
              <th className="text-quotex-text font-semibold">Status</th>
              <th className="text-quotex-text font-semibold">Tax Name</th>
              <th className="text-quotex-text font-semibold">Rate</th>
              <th className="text-quotex-text font-semibold">Percentage</th>
              <th className="text-quotex-text font-semibold">Description</th>
              <th className="text-quotex-text font-semibold">Created</th>
              <th className="text-quotex-text font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {taxes.map((tax) => (
              <tr
                key={tax.id}
                className="group hover:bg-quotex-bg/30 transition-colors duration-200"
              >
                <td className="px-6 py-4">
                  {tax.is_active ? (
                    <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-success/10 text-quotex-success border border-quotex-success/20">
                      <div className="w-1.5 h-1.5 bg-quotex-success rounded-full mr-2" />
                      Active
                    </span>
                  ) : (
                    <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-quotex-error/10 text-quotex-error border border-quotex-error/20">
                      <div className="w-1.5 h-1.5 bg-quotex-error rounded-full mr-2" />
                      Inactive
                    </span>
                  )}
                </td>
                <td className="px-6 py-4 min-w-0">
                  <div className="flex items-center space-x-3 min-w-0">
                    <div className="w-8 h-8 bg-primary/10 rounded-lg flex items-center justify-center shrink-0">
                      <svg
                        className="w-4 h-4 text-primary"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth="2"
                          d="M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z"
                        />
                      </svg>
                    </div>
                    <span className="font-semibold text-quotex-text truncate">{tax.name}</span>
                  </div>
                </td>
                <td className="px-6 py-4">
                  <span className="font-mono text-quotex-text bg-quotex-bg px-2 py-1 rounded">
                    {Number(tax.rate).toFixed(3)}
                  </span>
                </td>
                <td className="px-6 py-4">
                  <span className="inline-flex items-center px-3 py-1 rounded-full text-sm font-medium bg-primary/10 text-primary">
                    {Number(tax.percentage).toFixed(2)}%
                  </span>
                </td>
                <td className="px-6 py-4 min-w-0">
                  <div className="max-w-xs min-w-0">
                    {tax.description ? (
                      <span className="block text-quotex-text truncate">{tax.description}</span>
                    ) : (
                      <span className="text-quotex-text-muted italic">No description</span>
                    )}
                  </div>
                </td>
                <td className="px-6 py-4">
                  <span className="text-sm text-quotex-text-muted">
                    {formatDate(tax.created_at)}
                  </span>
                </td>
                <td className="px-6 py-4">
                  <div className="flex items-center space-x-2 opacity-0 group-hover:opacity-100 focus-within:opacity-100 max-md:opacity-100 transition-opacity duration-200">
                    <button
                      type="button"
                      className="btn btn-xs bg-quotex-success/10 text-quotex-success hover:bg-quotex-success hover:text-quotex-surface border-0 transition-all duration-200"
                      onClick={() => onEdit(tax)}
                      disabled={busyId === tax.id}
                      title="Edit Tax"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className={`btn btn-xs border-0 transition-all duration-200 hover:text-quotex-surface ${
                        tax.is_active
                          ? 'bg-secondary/10 text-secondary hover:bg-secondary'
                          : 'bg-quotex-success/10 text-quotex-success hover:bg-quotex-success'
                      }`}
                      onClick={() => onToggle(tax)}
                      disabled={busyId === tax.id}
                      aria-busy={busyId === tax.id}
                      title={tax.is_active ? 'Deactivate Tax' : 'Activate Tax'}
                    >
                      {busyId === tax.id ? (
                        <span className="loading loading-spinner loading-xs" aria-hidden />
                      ) : tax.is_active ? (
                        'Pause'
                      ) : (
                        'Activate'
                      )}
                    </button>
                    <button
                      type="button"
                      className="btn btn-xs bg-quotex-error/10 text-quotex-error hover:bg-quotex-error hover:text-quotex-surface border-0 transition-all duration-200"
                      onClick={() => onDelete(tax)}
                      disabled={busyId === tax.id}
                      title="Delete Tax"
                    >
                      Delete
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </AsyncState>
    </div>
  )
}
