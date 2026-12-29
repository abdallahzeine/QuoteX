import { api } from './client'

// The shape of a template (config version 2). docs/pdf-documents.md explains
// each option; backend/print_presets validates the same rules.

export type DocumentType = 'quote' | 'delivery_note'

export type TemplateSectionId =
  | 'header'
  | 'customer'
  | 'items'
  | 'totals'
  | 'terms'
  | 'signature'
  | 'footer'

export type TemplateSection = {
  id: TemplateSectionId
  visible: boolean
  label?: string | null
}

export type TemplateFieldId =
  | 'company.name'
  | 'company.email'
  | 'company.phone'
  | 'company.website'
  | 'company.logo'
  | 'company.address'
  | 'company.tax_code'
  | 'company.commercial_registration'
  | 'customer.name'
  | 'customer.phone'
  | 'doc.title'
  | 'doc.number'
  | 'doc.date'
  | 'doc.due_date'
  | 'doc.reference'
  | 'doc.page_number'
  | 'totals.subtotal'
  | 'totals.discount'
  | 'totals.tax'
  | 'totals.total'

export type TemplateField = {
  visible: boolean
  label: string | null
}

export type TemplateItemColumnId =
  | 'index'
  | 'name'
  | 'description'
  | 'model_number'
  | 'manufacturer'
  | 'quantity'
  | 'unit_price'
  | 'total_price'

export type TemplateItemColumn = {
  // A TemplateItemColumnId prints document data. Any other non-empty string is
  // a custom column: a header label over blank cells.
  id: string
  visible: boolean
  label: string
}

export type TemplateBlockPlacement =
  | 'header_after'
  | 'customer_after'
  | 'items_after'
  | 'totals_after'
  | 'terms_before'
  | 'terms_after'

export type TemplateBlock = {
  id: string
  placement: TemplateBlockPlacement
  title: string
  content: string
  order?: number
}

export type TemplateThemeId =
  | 'blueprint'
  | 'corporate'
  | 'elegant'
  | 'executive'
  | 'forest'
  | 'minimal'
  | 'modern'
  | 'professional'
  | 'vivid'

type TemplateTableStyle =
  | 'line'
  | 'grid'
  | 'minimal'
  | 'striped'
  | 'bordered'
  | 'primary-header'

export type TemplateStyle = {
  theme: TemplateThemeId
  /** `#rrggbb`, or null to use the theme's own colour. */
  accent_color: string | null
  font: 'theme' | 'sans' | 'serif'
  page_size: 'a4' | 'letter'
  density: 'compact' | 'comfortable' | 'spacious'
  table_style: TemplateTableStyle
  header_layout: 'logo-left' | 'logo-right' | 'centered'
  logo_size: 'small' | 'medium' | 'large'
  running_header: boolean
}

export type TemplateConfig = {
  version: number
  document_type: DocumentType
  title: string
  number_label: string
  sections: TemplateSection[]
  fields: Record<TemplateFieldId, TemplateField>
  item_columns: TemplateItemColumn[]
  custom_blocks: TemplateBlock[]
  style: TemplateStyle
  /** Money is only on quotes. */
  currency?: string
  due_days: number | null
  terms_text: string
  footer_text: string
  watermark: string
  signature_labels: string[]
  /** Delivery notes only: which signature label the receiver's name goes on. */
  receiver_line?: number
}

// The one editable template of a document type. Until the user saves a change
// (is_factory === true), config is the built-in default and id is null.
export type TemplateResponse = {
  document_type: DocumentType
  config: TemplateConfig
  is_factory: boolean
  config_version: number
  id: number | null
  created_at: string | null
  updated_at: string | null
}

export function fetchPrintTemplate(documentType: DocumentType) {
  return api.get<TemplateResponse>('/api/print-presets/', {
    params: { document_type: documentType },
  })
}

export function savePrintTemplate(documentType: DocumentType, config: TemplateConfig) {
  return api.put<TemplateResponse>('/api/print-presets/', {
    document_type: documentType,
    config,
  })
}

export function resetPrintTemplate(documentType: DocumentType) {
  return api.delete('/api/print-presets/', {
    params: { document_type: documentType },
  })
}
