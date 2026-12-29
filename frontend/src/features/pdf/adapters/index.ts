// API detail payloads to the plain model the document is drawn from.
import type { DeliveryNoteDetail } from '../../../api/deliveryNotes'
import type { DiscountType, QuoteCompany, QuoteDetail, QuoteTaxProfile } from '../../../api/quotes'
import type { PdfCompany, PdfDocumentItem, PdfDocumentModel, PdfTotals } from '../types'

type Text = string | null | undefined

const join = (parts: Text[], separator: string) =>
  parts.map((part) => part?.trim() ?? '').filter(Boolean).join(separator)

/** Street, then city and country, each line taking its own text direction. */
function addressLines(company: QuoteCompany): string {
  const structured = join(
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
  return structured || join([company.full_address || company.city], '\n')
}

/** Stored company text from the document itself, with the live logo URL. */
function toCompany(company: QuoteCompany | null | undefined): PdfCompany {
  if (!company) {
    return {
      name: '',
      email: '',
      phone: '',
      website: '',
      address: '',
      taxCode: '',
      commercialRegistration: '',
      logoUrl: null,
    }
  }
  return {
    name: company.name || '',
    email: company.email || '',
    phone: company.phone || '',
    website: company.website || '',
    address: addressLines(company),
    taxCode: company.tax_code || '',
    commercialRegistration: company.commercial_registration || '',
    logoUrl: company.logo || null,
  }
}

type ApiItem = {
  id: number
  product: { name: string; description: string; model_number: string; manfacturer: string }
  quantity: number
  unit_price?: string
  total_price?: string
}

function toItems(items: ApiItem[]): PdfDocumentItem[] {
  return items.map(({ id, product, quantity, unit_price, total_price }) => ({
    id,
    name: product.name || '',
    description: product.description || '',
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
  discount_type: DiscountType
  discount_value: string
  discount_amount: string
  net_subtotal: string
  tax_amount: string
  total: string
}

/** "VAT 15%", or only the percentage when the rate was typed in by hand. */
function taxLabel(document: Priced): string | null {
  const rate = Number((document.effective_tax_rate_percentage || 0).toFixed(4))
  const name = document.tax_display_name?.trim() ?? ''
  // The server words a hand-typed rate as "Manual Rate (15.00%)".
  const profile = name && !name.startsWith('Manual Rate') ? name : ''
  if (!rate && !profile) return null
  return profile ? `${profile} ${rate}%` : `${rate}%`
}

const discountOf = (document: Priced): PdfTotals['discount'] =>
  Number(document.discount_amount) > 0
    ? {
        detail:
          document.discount_type === 'percent' ? `${Number(document.discount_value)}%` : null,
        amount: document.discount_amount,
        netSubtotal: document.net_subtotal,
      }
    : null

const toTotals = (document: Priced): PdfTotals => ({
  subtotal: document.subtotal,
  discount: discountOf(document),
  taxLabel: taxLabel(document),
  taxAmount: document.tax_amount,
  total: document.total,
})

const customerOf = ({ name, phone }: { name: string; phone: string }) => ({
  name: name || '',
  phone: phone || '',
})

const companyTerms = (company: QuoteCompany | null | undefined) => company?.terms?.trim() ?? ''

export function quoteToPdfModel(quote: QuoteDetail): PdfDocumentModel {
  return {
    documentType: 'quote',
    number: String(quote.id),
    date: quote.quote_date || quote.created_at,
    reference: '',
    company: toCompany(quote.company),
    customer: customerOf(quote.customer),
    items: toItems(quote.items),
    totals: toTotals(quote),
    companyTerms: companyTerms(quote.company),
    receivedBy: '',
  }
}

export function deliveryNoteToPdfModel(note: DeliveryNoteDetail): PdfDocumentModel {
  return {
    documentType: 'delivery_note',
    number: note.delivery_number,
    date: (note.status === 'delivered' && note.delivery_date) || note.created_at,
    reference: `Quote ${note.quote.id}`,
    company: toCompany(note.company),
    customer: customerOf(note.customer),
    items: toItems(note.items),
    totals: null,
    companyTerms: companyTerms(note.company),
    receivedBy: note.received_by || '',
  }
}
