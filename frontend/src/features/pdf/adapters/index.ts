// API detail payloads to the plain model the document is drawn from.
import type { Company } from '../../../api/companies'
import type { DeliveryNoteDetail } from '../../../api/deliveryNotes'
import type { InvoiceDetail } from '../../../api/invoices'
import type { QuoteCompany, QuoteDetail, QuoteTaxProfile } from '../../../api/quotes'
import type { SalesOrderDetail } from '../../../api/salesOrders'
import type { PdfCompany, PdfDocumentItem, PdfDocumentModel, PdfTotals } from '../types'

type Text = string | null | undefined

const join = (parts: Text[], separator: string) =>
  parts.map((part) => part?.trim() ?? '').filter(Boolean).join(separator)

/** Street, then city and country, each line taking its own text direction. */
function addressLines(company: Company): string {
  return join(
    [
      join(
        [
          join([company.building, company.street], ' '),
          company.area,
          company.add_no && `Add. no. ${company.add_no.trim()}`,
        ],
        ', ',
      ),
      join([join([company.city, company.post_code], ' '), company.country], ', '),
      company.short_address,
    ],
    '\n',
  )
}

/** The full company record, or what the document itself carries when it is missing. */
function toCompany(company: Company | null, brief: QuoteCompany | null | undefined): PdfCompany {
  return {
    name: company?.name || brief?.name || '',
    email: company?.email || brief?.email || '',
    phone: company?.phone || brief?.phone || '',
    website: company?.website || '',
    address: company ? addressLines(company) : join([brief?.full_address || brief?.city], '\n'),
    taxCode: company?.tax_code || brief?.tax_code || '',
    commercialRegistration: company?.commercial_registration || '',
    logoUrl: company?.logo || null,
  }
}

type ApiItem = {
  id: number
  product: { name: string; model_number: string; manfacturer: string }
  quantity: number
  unit_price?: string
  total_price?: string
}

function toItems(items: ApiItem[]): PdfDocumentItem[] {
  return items.map(({ id, product, quantity, unit_price, total_price }) => ({
    id,
    name: product.name || '',
    modelNumber: product.model_number || '',
    manufacturer: product.manfacturer || '',
    quantity,
    ...(unit_price === undefined ? {} : { unitPrice: unit_price }),
    ...(total_price === undefined ? {} : { totalPrice: total_price }),
  }))
}

type Priced = {
  tax_profile: QuoteTaxProfile | null
  tax_display_name: string
  effective_tax_rate_percentage: number
  subtotal: string
  tax_amount: string
  total: string
}

/** "VAT 15%", or only the percentage when the rate was typed in by hand. */
function taxLabel(document: Priced): string | null {
  const rate = Number((document.effective_tax_rate_percentage || 0).toFixed(4))
  const name = document.tax_display_name?.trim() ?? ''
  // The server words a hand-typed rate as "Manual Rate (15.00%)".
  const profile = document.tax_profile && !name.startsWith('Manual Rate') ? name : ''
  if (!rate && !profile) return null
  return profile ? `${profile} ${rate}%` : `${rate}%`
}

const toTotals = (document: Priced): PdfTotals => ({
  subtotal: document.subtotal,
  taxLabel: taxLabel(document),
  taxAmount: document.tax_amount,
  total: document.total,
})

const customerOf = ({ name, phone }: { name: string; phone: string }) => ({
  name: name || '',
  phone: phone || '',
})

/** The order a document was made from, or else its quote. */
const origin = (
  order: { order_number: string } | null,
  quote: { id: number } | null,
): string => order?.order_number || (quote ? `Quote ${quote.id}` : '')

const companyTerms = (company: Company | null) => company?.terms?.trim() ?? ''

export function quoteToPdfModel(quote: QuoteDetail, company: Company | null): PdfDocumentModel {
  return {
    documentType: 'quote',
    number: String(quote.id),
    date: quote.quote_date || quote.created_at,
    references: [],
    company: toCompany(company, quote.company),
    customer: customerOf(quote.customer),
    items: toItems(quote.items),
    totals: toTotals(quote),
    payment: null,
    companyTerms: companyTerms(company),
    receivedBy: '',
  }
}

export function salesOrderToPdfModel(
  order: SalesOrderDetail,
  company: Company | null,
): PdfDocumentModel {
  return {
    documentType: 'sales_order',
    number: order.order_number,
    date: order.created_at,
    references: [origin(null, order.quote)].filter(Boolean),
    company: toCompany(company, order.company),
    customer: customerOf(order.customer),
    items: toItems(order.items),
    totals: toTotals(order),
    payment: null,
    companyTerms: companyTerms(company),
    receivedBy: '',
  }
}

export function deliveryNoteToPdfModel(
  note: DeliveryNoteDetail,
  company: Company | null,
): PdfDocumentModel {
  return {
    documentType: 'delivery_note',
    number: note.delivery_number,
    date: note.created_at,
    references: [origin(note.sales_order, note.quote)].filter(Boolean),
    company: toCompany(company, note.company),
    customer: customerOf(note.customer),
    items: toItems(note.items),
    totals: null,
    payment: null,
    companyTerms: companyTerms(company),
    receivedBy: note.received_by || '',
  }
}

export function invoiceToPdfModel(
  invoice: InvoiceDetail,
  company: Company | null,
): PdfDocumentModel {
  return {
    documentType: 'invoice',
    number: invoice.invoice_number,
    date: invoice.created_at,
    references: [
      origin(invoice.sales_order, invoice.quote),
      invoice.delivery_note?.delivery_number ?? '',
    ].filter(Boolean),
    company: toCompany(company, invoice.company),
    customer: customerOf(invoice.customer),
    items: toItems(invoice.items),
    totals: toTotals(invoice),
    payment: {
      status: invoice.status === 'paid' ? 'paid' : 'unpaid',
      method: invoice.payment_method || '',
      reference: invoice.payment_reference || '',
      paidAt: invoice.paid_at,
    },
    companyTerms: companyTerms(company),
    receivedBy: '',
  }
}
