import type { SalesOrderDetail } from '../../../api/salesOrders'

type Props = {
  order: SalesOrderDetail
}

export function SalesOrderParties({ order }: Props) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6 min-w-0">
        <h3 className="text-lg font-semibold text-quotex-text mb-4">From</h3>
        {order.company ? (
          <div className="space-y-1 text-quotex-text-muted break-words">
            <p className="font-medium text-quotex-text">{order.company.name}</p>
            {order.company.full_address && <p>{order.company.full_address}</p>}
            {order.company.email && <p>{order.company.email}</p>}
            {order.company.phone && <p>{order.company.phone}</p>}
            {order.company.tax_code && <p>Tax ID: {order.company.tax_code}</p>}
          </div>
        ) : (
          <div>
            <p className="font-medium text-quotex-text">No Company Recorded</p>
            <p className="text-sm text-quotex-text-muted">
              The source quote had no company selected
            </p>
          </div>
        )}
      </div>
      <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6 min-w-0">
        <h3 className="text-lg font-semibold text-quotex-text mb-4">To</h3>
        <div className="space-y-1 text-quotex-text-muted break-words">
          <p className="font-medium text-quotex-text">{order.customer.name}</p>
          {order.customer.phone && <p>{order.customer.phone}</p>}
        </div>
      </div>
    </div>
  )
}
