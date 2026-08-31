import type { QuoteDetail } from '../../../api/quotes'

type Props = {
  quote: QuoteDetail
}

export function QuoteParties({ quote }: Props) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6 min-w-0">
        <h3 className="text-lg font-semibold text-quotex-text mb-4">From</h3>
        {quote.company ? (
          <div className="space-y-1 text-quotex-text-muted break-words">
            <p className="font-medium text-quotex-text">{quote.company.name}</p>
            {quote.company.full_address && <p>{quote.company.full_address}</p>}
            {quote.company.email && <p>{quote.company.email}</p>}
            {quote.company.phone && <p>{quote.company.phone}</p>}
            {quote.company.tax_code && <p>Tax ID: {quote.company.tax_code}</p>}
          </div>
        ) : (
          <div>
            <p className="font-medium text-quotex-text">No Company Selected</p>
            <p className="text-sm text-quotex-text-muted">Edit this quote to select a company</p>
          </div>
        )}
      </div>
      <div className="bg-quotex-surface border border-quotex-border rounded-xl p-6 min-w-0">
        <h3 className="text-lg font-semibold text-quotex-text mb-4">To</h3>
        <div className="space-y-1 text-quotex-text-muted break-words">
          <p className="font-medium text-quotex-text">{quote.customer.name}</p>
          {quote.customer.phone && <p>{quote.customer.phone}</p>}
        </div>
      </div>
    </div>
  )
}
