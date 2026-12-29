import type { QuoteDetail } from '../../../api/quotes'
import { ProductDescription } from '../../../components/ui/ProductDescription'
import { formatMoney, formatPrice } from '../../../shared/format'

type Props = {
  quote: QuoteDetail
}

export function QuoteDetailItems({ quote }: Props) {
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
              const marginLoss =
                Number.isFinite(item.item_profit_margin) && item.item_profit_margin < 0
              return (
                <tr key={item.id} className="hover:bg-quotex-bg/30">
                  <td className="px-4 py-3 min-w-0">
                    <div className="font-medium text-quotex-text break-words max-w-[16rem]">
                      {item.product.name}
                    </div>
                    <ProductDescription
                      name={item.product.name}
                      description={item.product.description}
                      className="max-w-[16rem]"
                    />
                    <div className="text-sm text-quotex-text-muted">
                      {item.product.model_number || '—'}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">
                    {formatPrice(item.unit_price)}
                  </td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">
                    {formatPrice(item.cost_price)}
                  </td>
                  <td className="px-4 py-3 text-right text-quotex-text-muted">{item.quantity}</td>
                  <td className="px-4 py-3 text-right">
                    <div
                      className={`font-medium ${
                        Number(item.item_profit) < 0 ? 'text-quotex-error' : 'text-quotex-success'
                      }`}
                    >
                      {formatPrice(item.item_profit)}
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
                    {formatPrice(item.total_price)}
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
                    <div className="text-quotex-text">{formatPrice(quote.subtotal)}</div>
                  </div>
                  {quote.discount_type ? (
                    <div className="text-right">
                      <div className="text-quotex-text-muted">
                        Discount
                        {quote.discount_type === 'percent'
                          ? ` (${Number(quote.discount_value)}%)`
                          : ''}
                      </div>
                      <div className="text-quotex-text">
                        {formatPrice(`-${quote.discount_amount}`)}
                      </div>
                    </div>
                  ) : null}
                  <div className="text-right">
                    <div className="text-quotex-text-muted">Total Cost</div>
                    <div className="text-quotex-error">{formatPrice(quote.total_cost)}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-quotex-text-muted">Gross Profit</div>
                    <div
                      className={`font-medium ${
                        Number(quote.total_profit) < 0 ? 'text-quotex-error' : 'text-quotex-success'
                      }`}
                    >
                      {formatPrice(quote.total_profit)}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-quotex-text-muted">
                      Tax ({quote.tax_display_name}) (
                      {formatMoney(quote.effective_tax_rate_percentage)}%)
                    </div>
                    <div className="text-quotex-text">{formatPrice(quote.tax_amount)}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold text-quotex-text">Total</div>
                    <div className="font-bold text-lg text-primary">{formatPrice(quote.total)}</div>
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
