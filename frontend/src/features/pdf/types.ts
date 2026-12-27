import type { DocumentType, TemplateConfig } from '../../api/printTemplates'

// Everything here crosses postMessage into the render worker: plain data only.

export type PdfDocumentItem = {
  id: number
  name: string
  modelNumber: string
  manufacturer: string
  quantity: number
  /** Decimal strings from the API; absent on delivery notes. */
  unitPrice?: string
  totalPrice?: string
}

export type PdfCompany = {
  name: string
  email: string
  phone: string
  website: string
  address: string
  taxCode: string
  commercialRegistration: string
  /** Same-origin URL; the client loads it before rendering. */
  logoUrl: string | null
}

export type PdfTotals = {
  subtotal: string
  /** For example "VAT 15%"; null when no tax applies. */
  taxLabel: string | null
  taxAmount: string
  total: string
}

type PdfPayment = {
  status: 'paid' | 'unpaid'
  method: string
  reference: string
  paidAt: string | null
}

export type PdfDocumentModel = {
  documentType: DocumentType
  number: string
  /** ISO date the document was issued. */
  date: string | null
  /** Numbers of the documents this one came from, e.g. "SO-0012", "DN-0007". */
  references: string[]
  company: PdfCompany
  customer: { name: string; phone: string }
  items: PdfDocumentItem[]
  totals: PdfTotals | null
  payment: PdfPayment | null
  /** The company's own terms; the template's terms_text is added after them. */
  companyTerms: string
  /** Name already recorded as the receiver of a delivery, if any. */
  receivedBy: string
}

export type PdfRenderInput = {
  config: TemplateConfig
  model: PdfDocumentModel
}

/** Implemented in render/client.ts. Rejects with an AbortError when aborted. */
export type RenderPdf = (
  input: PdfRenderInput,
  options?: { signal?: AbortSignal },
) => Promise<Uint8Array<ArrayBuffer>>
