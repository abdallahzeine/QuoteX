import type { DocumentType, TemplateConfig } from '../../api/printTemplates'

// Everything here crosses postMessage into the render worker: plain data only.

export type PdfDocumentItem = {
  id: number
  name: string
  description: string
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
  /** Null without a discount. */
  discount: {
    /** "10%", or null for a fixed amount. */
    detail: string | null
    amount: string
    /** The subtotal after it. */
    netSubtotal: string
  } | null
  /** For example "VAT 15%"; null when no tax applies. */
  taxLabel: string | null
  taxAmount: string
  total: string
}

export type PdfDocumentModel = {
  documentType: DocumentType
  number: string
  /** ISO date the document was issued. */
  date: string | null
  /** The quote this document came from, e.g. "Quote 12"; empty when none. */
  reference: string
  company: PdfCompany
  customer: { name: string; phone: string }
  items: PdfDocumentItem[]
  totals: PdfTotals | null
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
