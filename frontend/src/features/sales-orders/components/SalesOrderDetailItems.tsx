import type { SalesOrderDetail } from '../../../api/salesOrders'
import { formatMoney } from '../../../shared/format'

type Props = {
  order: SalesOrderDetail
}

export function SalesOrderDetailItems({ order }: Props) {
  return (
    <div className="bg-quotex-surface border border-quotex-border rounded-xl overflow-hidden">
      <div className="p-6 border-b border-quotex-border flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-semibold text-quotex-text">Order Items</h3>
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-quotex-bg text-quotex-text-muted border border-quotex-border">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="inline-block size-4 shrink-0"
            aria-hidden
          >
            <path d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
          </svg>
          Locked
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="table w-full">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border">
              <th className="text-left text-quotex-text">Product</th>
              <th className="text-right text-quotex-text">Quantity</th>
              <th className="text-right text-quotex-text">Unit Price</th>
              <th className="text-right text-quotex-text">Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {order.items.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-quotex-text-muted">
                  No items on this sales order.
                </td>
              </tr>
            ) : (
              order.items.map((item) => (
                <tr key={item.id} className="hover:bg-quotex-bg/30">
                  <td className="px-4 py-3 min-w-0">
                    <div className="font-medium text-quotex-text break-words max-w-[16rem]">
                      {item.product.name}
                    </div>
                    <div className="text-sm text-quotex-text-muted">
                      {item.product.model_number || '—'}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">{item.quantity}</td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">
                    ${formatMoney(item.unit_price)}
                  </td>
                  <td className="px-4 py-3 text-right font-medium text-quotex-text">
                    ${formatMoney(item.total_price)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
          <tfoot className="bg-quotex-bg/50">
            <tr>
              <td colSpan={4} className="px-4 py-4">
                <div className="flex flex-wrap justify-end gap-6 text-sm">
                  <div className="text-right">
                    <div className="text-quotex-text-muted">Subtotal</div>
                    <div className="text-quotex-text">${formatMoney(order.subtotal)}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-quotex-text-muted">
                      Tax ({order.tax_display_name}) (
                      {formatMoney(order.effective_tax_rate_percentage)}%)
                    </div>
                    <div className="text-quotex-text">${formatMoney(order.tax_amount)}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold text-quotex-text">Total</div>
                    <div className="font-bold text-lg text-primary">${formatMoney(order.total)}</div>
                  </div>
                </div>
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  )
}
