import { Link } from 'react-router-dom'
import type { Customer } from '../../../api/customers'
import { btnPrimary } from '../../../components/ui/classes'
import { LoadError } from '../../../components/ui/LoadError'

type SortKey = 'name' | 'phone'

type CustomerTableProps = {
  customers: Customer[]
  error: string | null
  onRetry: () => void
  loading: boolean
  search: string
  deletingId: number | null
  ordering: string
  onSort: (key: SortKey) => void
  onEdit: (customer: Customer) => void
  onDelete: (customer: Customer) => void
  onAdd: () => void
}

function SortHeader({
  label,
  sortKey,
  ordering,
  onSort,
}: {
  label: string
  sortKey: SortKey
  ordering: string
  onSort: (key: SortKey) => void
}) {
  const active = ordering.replace('-', '') === sortKey
  const descending = ordering.startsWith('-') && active
  return (
    <th className="text-quotex-text font-semibold">
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        className="inline-flex items-center gap-1 hover:text-quotex-primary transition-colors"
        title={`Sort by ${label}`}
      >
        {label}
        <svg
          className={`w-3.5 h-3.5 transition-opacity ${active ? 'opacity-100' : 'opacity-30'}`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          {descending ? (
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 14l-7 7-7-7m14-8l-7 7-7-7" />
          ) : (
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M5 10l7-7 7 7m-14 8l7 7 7-7" />
          )}
        </svg>
      </button>
    </th>
  )
}

export function CustomerTable({
  customers,
  error,
  onRetry,
  loading,
  search,
  deletingId,
  ordering,
  onSort,
  onEdit,
  onDelete,
  onAdd,
}: CustomerTableProps) {
  return (
    <div className="overflow-x-auto">
      <table className="table w-full">
        <thead className="bg-quotex-bg/50">
          <tr className="border-b border-quotex-border">
            <SortHeader label="Customer" sortKey="name" ordering={ordering} onSort={onSort} />
            <SortHeader label="Contact" sortKey="phone" ordering={ordering} onSort={onSort} />
            <th className="text-quotex-text font-semibold">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-quotex-border">
          {loading ? (
            <tr>
              <td colSpan={3} className="px-6 py-12 text-center" role="status" aria-label="Loading">
                <span className="loading loading-spinner loading-md text-primary" aria-hidden />
              </td>
            </tr>
          ) : error ? (
            <tr>
              <td colSpan={3}>
                <LoadError message={error} onRetry={onRetry} />
              </td>
            </tr>
          ) : customers.length === 0 ? (
            <tr>
              <td colSpan={3} className="px-6 py-12 text-center">
                <div className="space-y-4">
                  <div className="w-16 h-16 bg-gradient-to-br from-secondary/10 to-secondary/20 rounded-full flex items-center justify-center mx-auto">
                    <svg
                      className="w-8 h-8 text-secondary"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"
                      />
                    </svg>
                  </div>
                  <div>
                    <h3 className="text-lg font-medium text-quotex-text">
                      {search ? 'No customers found' : 'No Customers Yet'}
                    </h3>
                    <p className="text-quotex-text-muted">
                      {search
                        ? 'Try adjusting your search terms.'
                        : 'Add your first customer to get started!'}
                    </p>
                  </div>
                  {!search && (
                    <button
                      type="button"
                      onClick={onAdd}
                      className={btnPrimary}
                    >
                      <svg
                        className="w-4 h-4 mr-2"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth="2"
                          d="M12 4v16m8-8H4"
                        />
                      </svg>
                      Add Your First Customer
                    </button>
                  )}
                </div>
              </td>
            </tr>
          ) : (
            customers.map((customer) => (
              <tr
                key={customer.id}
                className="group hover:bg-quotex-bg/30 transition-colors duration-200"
              >
                <td className="px-6 py-4 min-w-0">
                  <div className="flex items-center space-x-3 min-w-0">
                    <div className="w-10 h-10 bg-gradient-to-br from-primary/10 to-primary/20 rounded-full flex items-center justify-center shrink-0">
                      <svg
                        className="w-5 h-5 text-primary"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth="2"
                          d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"
                        />
                      </svg>
                    </div>
                    <div className="min-w-0">
                      <Link
                        to={`/customers/${customer.id}/`}
                        className="font-semibold text-quotex-text truncate hover:text-primary transition-colors"
                        title="View customer profile"
                      >
                        {customer.name}
                      </Link>
                      <div className="text-sm text-quotex-text-muted">
                        Customer ID: #{customer.id}
                      </div>
                    </div>
                  </div>
                </td>
                <td className="px-6 py-4">
                  {customer.phone ? (
                    <div className="flex items-center space-x-2">
                      <svg
                        className="w-4 h-4 text-quotex-text-muted"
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
                      <span className="text-quotex-text">{customer.phone}</span>
                    </div>
                  ) : (
                    <span className="text-quotex-text-muted italic">No phone number</span>
                  )}
                </td>
                <td className="px-6 py-4">
                  <div className="flex items-center space-x-2">
                    <Link
                      to={`/customers/${customer.id}/`}
                      className="btn btn-xs bg-quotex-primary/10 text-quotex-primary hover:bg-quotex-primary hover:text-quotex-surface border-0 transition-all duration-200"
                      title="View profile"
                    >
                      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                      </svg>
                      View
                    </Link>
                    <button
                      type="button"
                      onClick={() => onEdit(customer)}
                      className="btn btn-xs bg-quotex-primary/10 text-quotex-primary hover:bg-quotex-primary hover:text-quotex-surface border-0 transition-all duration-200"
                      title="Edit Customer"
                    >
                      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
                      disabled={deletingId === customer.id}
                      aria-busy={deletingId === customer.id}
                      onClick={() => onDelete(customer)}
                      className="btn btn-xs bg-quotex-error/10 text-quotex-error hover:bg-quotex-error hover:text-quotex-surface border-0 transition-all duration-200"
                      title="Delete Customer"
                    >
                      {deletingId === customer.id ? (
                        <span className="loading loading-spinner loading-xs" aria-hidden />
                      ) : (
                        <>
                          <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth="2"
                              d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                            />
                          </svg>
                          Delete
                        </>
                      )}
                    </button>
                  </div>
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  )
}
