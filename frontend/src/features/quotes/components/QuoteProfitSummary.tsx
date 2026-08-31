import type { QuoteDetail } from '../../../api/quotes'
import { formatMoney } from '../../../shared/format'

type Props = {
  quote: QuoteDetail
}

export function QuoteProfitSummary({ quote }: Props) {
  return (
    <div className="bg-quotex-surface border border-quotex-border rounded-xl p-4 sm:p-6 min-w-0">
      <h3 className="text-lg font-semibold text-quotex-text mb-4">Profit Summary</h3>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 min-w-0">
        <div className="text-center p-4 bg-quotex-success/5 rounded-lg border border-quotex-success/20 min-w-0">
          <p className="text-sm text-quotex-text-muted mb-1">Total Profit</p>
          <p className="text-2xl font-bold text-quotex-success break-words">
            ${formatMoney(quote.total_profit)}
          </p>
        </div>
        <div className="text-center p-4 bg-primary/5 rounded-lg border border-primary/20 min-w-0">
          <p className="text-sm text-quotex-text-muted mb-1">Total Cost</p>
          <p className="text-2xl font-bold text-primary break-words">
            ${formatMoney(quote.total_cost)}
          </p>
        </div>
        <div className="text-center p-4 bg-quotex-accent/5 rounded-lg border border-quotex-accent/20 min-w-0">
          <p className="text-sm text-quotex-text-muted mb-1">Profit Margin</p>
          <p className="text-2xl font-bold text-quotex-accent break-words">
            {formatMoney(quote.profit_margin_percentage)}%
          </p>
        </div>
      </div>
    </div>
  )
}
