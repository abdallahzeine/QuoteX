import type { Company } from '../../../api/companies'
import type { DeliveryNoteDetail } from '../../../api/deliveryNotes'
import type { PrintPresetConfig } from '../../../api/printTemplates'
import { PrintDocument, type PrintViewModel } from '../../print/components/PrintDocument'

type Props = {
  note: DeliveryNoteDetail
  company: Company | null
  config: PrintPresetConfig
}

export function DeliveryNotePrintDocument({ note, company, config }: Props) {
  const model: PrintViewModel = {
    number: note.delivery_number,
    date: note.created_at,
    reference: note.sales_order?.order_number ?? `Quote #${note.quote?.id ?? ''}`.trim(),
    customer: note.customer,
    company: {
      name: company?.name || note.company?.name || 'Company Name',
      email: company?.email || note.company?.email || '',
      phone: company?.phone || note.company?.phone || '',
      website: company?.website || '',
      logo: company?.logo || null,
      taxCode: company?.tax_code || note.company?.tax_code || '',
      commercialReg: company?.commercial_registration || '',
    },
    items: note.items.map((item) => ({
      id: item.id,
      name: item.product.name,
      description: item.product.model_number || '-',
      quantity: item.quantity,
    })),
    totals: null,
    terms: [],
  }

  return <PrintDocument config={config} model={model} />
}
