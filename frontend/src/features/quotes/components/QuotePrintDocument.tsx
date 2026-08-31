import type { Company } from '../../../api/companies'
import type { PrintPresetConfig } from '../../../api/printTemplates'
import type { QuoteDetail } from '../../../api/quotes'
import { PrintDocument, type PrintViewModel } from '../../print/components/PrintDocument'

type Props = {
  quote: QuoteDetail
  company: Company | null
  config: PrintPresetConfig
}

export function QuotePrintDocument({ quote, company, config }: Props) {
  const companyTerms = company?.terms || ''
  const taxPct = quote.tax_profile ? Math.round(quote.tax_profile.percentage) : null
  const model: PrintViewModel = {
    number: quote.id,
    date: quote.created_at || quote.quote_date,
    customer: quote.customer,
    company: {
      name: company?.name || quote.company?.name || 'Company Name',
      email: company?.email || quote.company?.email || '',
      phone: company?.phone || quote.company?.phone || '',
      website: company?.website || '',
      logo: company?.logo || null,
      taxCode: company?.tax_code || quote.company?.tax_code || '',
      commercialReg: company?.commercial_registration || '',
    },
    items: quote.items.map((item) => ({
      id: item.id,
      name: item.product.name,
      description: item.product.model_number || '-',
      quantity: item.quantity,
      unit_price: item.unit_price,
      total_price: item.total_price,
    })),
    totals: {
      subtotal: quote.subtotal,
      taxLabel: quote.tax_profile && taxPct != null ? `Tax ${taxPct}%` : null,
      taxAmount: quote.tax_amount,
      total: quote.total,
    },
    terms: companyTerms
      ? [companyTerms, 'This quote is valid for 14 days after release date']
      : ['This quote is valid for 14 days after release date'],
  }

  return <PrintDocument config={config} model={model} />
}
