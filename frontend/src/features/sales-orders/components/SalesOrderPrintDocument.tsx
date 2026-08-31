import type { Company } from '../../../api/companies'
import type { PrintPresetConfig } from '../../../api/printTemplates'
import type { SalesOrderDetail } from '../../../api/salesOrders'
import { PrintDocument, type PrintViewModel } from '../../print/components/PrintDocument'

type Props = {
  order: SalesOrderDetail
  company: Company | null
  config: PrintPresetConfig
}

export function SalesOrderPrintDocument({ order, company, config }: Props) {
  const companyTerms = company?.terms || ''
  const taxPct = order.tax_profile ? Math.round(order.tax_profile.percentage) : null
  const model: PrintViewModel = {
    number: order.order_number,
    date: order.created_at,
    reference: `Quote #${order.quote.id}`,
    customer: order.customer,
    company: {
      name: company?.name || order.company?.name || 'Company Name',
      email: company?.email || order.company?.email || '',
      phone: company?.phone || order.company?.phone || '',
      website: company?.website || '',
      logo: company?.logo || null,
      taxCode: company?.tax_code || order.company?.tax_code || '',
      commercialReg: company?.commercial_registration || '',
    },
    items: order.items.map((item) => ({
      id: item.id,
      name: item.product.name,
      description: item.product.model_number || '-',
      quantity: item.quantity,
      unit_price: item.unit_price,
      total_price: item.total_price,
    })),
    totals: {
      subtotal: order.subtotal,
      taxLabel: order.tax_profile && taxPct != null ? `Tax ${taxPct}%` : null,
      taxAmount: order.tax_amount,
      total: order.total,
    },
    terms: companyTerms ? [companyTerms] : [],
  }

  return <PrintDocument config={config} model={model} />
}
