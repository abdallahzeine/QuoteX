import type { QuoteDetail } from '../../../api/quotes'
import { formatMoney } from '../../../shared/format'

type Props = {
  quote: QuoteDetail
}

function signedMoney(value: string | number): { text: string; isLoss: boolean } {
  const num = typeof value === 'number' ? value : parseFloat(value)
  if (Number.isFinite(num) && num < 0) {
    return { text: `-$${formatMoney(Math.abs(num))}`, isLoss: true }
  }
  return { text: `$${formatMoney(value)}`, isLoss: false }
}

export function QuoteDetailItems({ quote }: Props) {
  const grossProfit = signedMoney(quote.total_profit)

  return (
    <div className="bg-quotex-surface border border-quotex-border rounded-xl overflow-hidden">
      <div className="p-6 border-b border-quotex-border">
        <h3 className="text-lg font-semibold text-quotex-text">Quote Items</h3>
      </div>
      <div className="overflow-x-auto">
        <table className="table w-full">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border">
              <th className="text-left text-quotex-text">Product</th>
              <th className="text-right text-quotex-text">Unit Price</th>
              <th className="text-right text-quotex-text">Cost</th>
              <th className="text-right text-quotex-text">Quantity</th>
              <th className="text-right text-quotex-text">Profit</th>
              <th className="text-right text-quotex-text">Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {quote.items.map((item) => {
              const itemProfit = signedMoney(item.item_profit)
              const marginLoss =
                Number.isFinite(item.item_profit_margin) && item.item_profit_margin < 0
              return (
                <tr key={item.id} className="hover:bg-quotex-bg/30">
                  <td className="px-4 py-3 min-w-0">
                    <div className="font-medium text-quotex-text break-words max-w-[16rem]">
                      {item.product.name}
                    </div>
                    <div className="text-sm text-quotex-text-muted">
                      {item.product.model_number || '—'}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">
                    ${formatMoney(item.unit_price)}
                  </td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">
                    ${formatMoney(item.cost_price)}
                  </td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">{item.quantity}</td>
                  <td className="px-4 py-3 text-right">
                    <div
                      className={`font-medium ${
                        itemProfit.isLoss ? 'text-quotex-error' : 'text-quotex-success'
                      }`}
                    >
                      {itemProfit.text}
                    </div>
                    <div
                      className={`text-xs ${
                        marginLoss ? 'text-quotex-error' : 'text-quotex-text-muted'
                      }`}
                    >
                      {formatMoney(item.item_profit_margin)}%
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right font-medium text-quotex-text">
                    ${formatMoney(item.total_price)}
                  </td>
                </tr>
              )
            })}
          </tbody>
          <tfoot className="bg-quotex-bg/50">
            <tr>
              <td colSpan={6} className="px-4 py-4">
                <div className="flex flex-wrap justify-end gap-6 text-sm">
                  <div className="text-right">
                    <div className="text-quotex-text-muted">Subtotal</div>
                    <div className="text-quotex-text">${formatMoney(quote.subtotal)}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-quotex-text-muted">Total Cost</div>
                    <div className="text-quotex-error">${formatMoney(quote.total_cost)}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-quotex-text-muted">Gross Profit</div>
                    <div
                      className={`font-medium ${
                        grossProfit.isLoss ? 'text-quotex-error' : 'text-quotex-success'
                      }`}
                    >
                      {grossProfit.text}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-quotex-text-muted">
                      Tax ({quote.tax_display_name}) (
                      {formatMoney(quote.effective_tax_rate_percentage)}%)
                    </div>
                    <div className="text-quotex-text">${formatMoney(quote.tax_amount)}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold text-quotex-text">Total</div>
                    <div className="font-bold text-lg text-primary">${formatMoney(quote.total)}</div>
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
