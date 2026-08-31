import type { Company } from '../../../api/companies'
import type { InvoiceDetail } from '../../../api/invoices'
import type { PrintPresetConfig } from '../../../api/printTemplates'
import { formatMoney } from '../../../shared/format'
import { PrintDocument, type PrintViewModel } from '../../print/components/PrintDocument'

type Props = {
  invoice: InvoiceDetail
  company: Company | null
  config: PrintPresetConfig
}

export function InvoicePrintDocument({ invoice, company, config }: Props) {
  const companyTerms = company?.terms || ''
  const model: PrintViewModel = {
    number: invoice.invoice_number,
    date: invoice.created_at,
    reference: (
      <>
        {invoice.sales_order?.order_number ??
          (invoice.quote ? `Quote #${invoice.quote.id}` : '')}
        {invoice.delivery_note ? (
          <>
            <br />
            {invoice.delivery_note.delivery_number}
          </>
        ) : null}
      </>
    ),
    customer: invoice.customer,
    company: {
      name: company?.name || invoice.company?.name || 'Company Name',
      email: company?.email || invoice.company?.email || '',
      phone: company?.phone || invoice.company?.phone || '',
      website: company?.website || '',
      logo: company?.logo || null,
      taxCode: company?.tax_code || invoice.company?.tax_code || '',
      commercialReg: company?.commercial_registration || '',
    },
    items: invoice.items.map((item) => ({
      id: item.id,
      name: item.product.name,
      description: item.product.model_number || '-',
      quantity: item.quantity,
      unit_price: item.unit_price,
      total_price: item.total_price,
    })),
    totals: {
      subtotal: invoice.subtotal,
      taxLabel: invoice.tax_display_name
        ? `Tax ${invoice.tax_display_name} (${formatMoney(invoice.effective_tax_rate_percentage)}%)`
        : null,
      taxAmount: invoice.tax_amount,
      total: invoice.total,
    },
    terms: companyTerms ? [companyTerms, 'Payment due within 30 days'] : ['Payment due within 30 days'],
    paymentStatus: invoice.status === 'paid' ? 'PAID' : 'UNPAID',
  }

  return <PrintDocument config={config} model={model} />
}
