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

export function QuoteProfitSummary({ quote }: Props) {
  const profit = signedMoney(quote.total_profit)
  const marginLoss = Number.isFinite(quote.profit_margin_percentage) && quote.profit_margin_percentage < 0

  return (
    <div className="bg-quotex-surface border border-quotex-border rounded-xl p-4 sm:p-6 min-w-0">
      <h3 className="text-lg font-semibold text-quotex-text mb-4">Profit Summary</h3>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 min-w-0">
        <div
          className={`text-center p-4 rounded-lg border min-w-0 ${
            profit.isLoss
              ? 'bg-quotex-error/5 border-quotex-error/20'
              : 'bg-quotex-success/5 border-quotex-success/20'
          }`}
        >
          <p className="text-sm text-quotex-text-muted mb-1">Total Profit</p>
          <p
            className={`text-2xl font-bold break-words ${
              profit.isLoss ? 'text-quotex-error' : 'text-quotex-success'
            }`}
          >
            {profit.text}
          </p>
        </div>
        <div className="text-center p-4 bg-primary/5 rounded-lg border border-primary/20 min-w-0">
          <p className="text-sm text-quotex-text-muted mb-1">Total Cost</p>
          <p className="text-2xl font-bold text-primary break-words">
            ${formatMoney(quote.total_cost)}
          </p>
        </div>
        <div
          className={`text-center p-4 rounded-lg border min-w-0 ${
            marginLoss
              ? 'bg-quotex-error/5 border-quotex-error/20'
              : 'bg-quotex-accent/5 border-quotex-accent/20'
          }`}
        >
          <p className="text-sm text-quotex-text-muted mb-1">Profit Margin</p>
          <p
            className={`text-2xl font-bold break-words ${
              marginLoss ? 'text-quotex-error' : 'text-quotex-accent'
            }`}
          >
            {formatMoney(quote.profit_margin_percentage)}%
          </p>
        </div>
      </div>
    </div>
  )
}
