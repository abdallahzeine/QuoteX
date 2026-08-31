import type { SalesOrderListItem } from '../../../api/salesOrders'
import { formatDate, formatMoney } from '../../../shared/format'
import { Link } from 'react-router-dom'
import { Panel } from '../../../components/ui/Panel'
import { SalesOrderStatusBadge } from './SalesOrderStatusBadge'

type Props = {
  results: SalesOrderListItem[]
  loading: boolean
  hasData: boolean
  hasFilters: boolean
}

export function SalesOrderTable({ results, loading, hasData, hasFilters }: Props) {
  return (
    <Panel
      header={
        <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
          <h2 className="text-lg font-semibold text-quotex-text">Sales Order History</h2>
          <span className="bg-quotex-bg px-3 py-1 rounded-full text-sm text-quotex-text-muted shrink-0">
            {results.length} Sales Orders
          </span>
        </div>
      }
    >
      <div className="overflow-x-auto">
        <table className="table w-full">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border">
              <th className="text-quotex-text font-semibold">Order #</th>
              <th className="text-quotex-text font-semibold">Quote</th>
              <th className="text-quotex-text font-semibold">Customer</th>
              <th className="text-quotex-text font-semibold">Date</th>
              <th className="text-quotex-text font-semibold">Total</th>
              <th className="text-quotex-text font-semibold">Status</th>
              <th className="text-quotex-text font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {loading && !hasData ? (
              <tr>
                <td colSpan={7} className="px-6 py-12 text-center" role="status" aria-label="Loading">
                  <span className="loading loading-spinner loading-md text-primary" aria-hidden />
                </td>
              </tr>
            ) : results.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-6 py-12 text-center">
                  <div className="space-y-3">
                    <h3 className="text-lg font-medium text-quotex-text">No Sales Orders Found</h3>
                    <p className="text-quotex-text-muted">
                      {hasFilters
                        ? 'No sales orders match the current filters.'
                        : 'Convert an accepted quote from its detail page to create a sales order.'}
                    </p>
                  </div>
                </td>
              </tr>
            ) : (
              results.map((order) => (
                <tr
                  key={order.id}
                  className="group hover:bg-quotex-bg/30 transition-colors duration-200"
                >
                  <td className="px-6 py-4">
                    <Link
                      to={`/sales-orders/${order.id}/`}
                      className="text-sm font-mono text-primary hover:underline"
                    >
                      {order.order_number}
                    </Link>
                  </td>
                  <td className="px-6 py-4">
                    <Link
                      to={`/quotes/${order.quote.id}/`}
                      className="text-sm font-mono text-quotex-text-muted hover:text-primary"
                    >
                      #{order.quote.id}
                    </Link>
                  </td>
                  <td className="px-6 py-4 min-w-0">
                    <div className="font-semibold text-quotex-text max-w-[14rem] truncate">
                      {order.customer.name}
                    </div>
                    {order.customer.phone && (
                      <div className="text-sm text-quotex-text-muted">{order.customer.phone}</div>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <span className="text-sm text-quotex-text-muted">
                      {formatDate(order.created_at)}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <span className="text-lg font-bold text-quotex-success">
                      ${formatMoney(order.total)}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <SalesOrderStatusBadge status={order.status} />
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center space-x-2 opacity-0 group-hover:opacity-100 focus-within:opacity-100 max-md:opacity-100 transition-opacity duration-200">
                      <Link
                        to={`/sales-orders/${order.id}/`}
                        className="btn btn-xs bg-primary/10 text-primary hover:bg-primary hover:text-quotex-surface border-0"
                      >
                        View
                      </Link>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}
