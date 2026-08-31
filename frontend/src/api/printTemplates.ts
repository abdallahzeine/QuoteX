import { api } from './client'

export type DocumentType = 'quote' | 'sales_order' | 'delivery_note' | 'invoice'

export type PrintPresetSectionId =
  | 'header'
  | 'customer'
  | 'items'
  | 'totals'
  | 'payment_status'
  | 'terms'
  | 'signature'
  | 'footer'

export type PrintPresetSection = {
  id: PrintPresetSectionId
  visible: boolean
  label?: string | null
}

export type PrintPresetField = {
  visible: boolean
  label: string | null
}

export type PrintPresetItemColumnId =
  | 'index'
  | 'name'
  | 'description'
  | 'quantity'
  | 'unit_price'
  | 'total_price'

export type PrintPresetItemColumn = {
  // A built-in PrintPresetItemColumnId binds to rendered document data;
  // any other non-empty string is a custom column that renders only a
  // header label and blank cells.
  id: string
  visible: boolean
  label: string
}

export type PrintPresetCustomBlockPlacement =
  | 'header_after'
  | 'customer_after'
  | 'items_after'
  | 'totals_after'
  | 'terms_before'
  | 'terms_after'

export type PrintPresetCustomBlock = {
  id: string
  placement: PrintPresetCustomBlockPlacement
  title: string
  content: string
  order?: number
}

export type PrintPresetConfig = {
  version: number
  document_type: DocumentType
  title: string
  number_label: string
  sections: PrintPresetSection[]
  fields: Record<string, PrintPresetField>
  item_columns: PrintPresetItemColumn[]
  custom_blocks: PrintPresetCustomBlock[]
}

// The single editable template for one document type.  When no customization
// has been saved yet (is_factory === true) the config is the built-in default
// and id/updated_at are null.
export type PrintTemplateResponse = {
  document_type: DocumentType
  config: PrintPresetConfig
  is_factory: boolean
  config_version: number
  id: number | null
  created_at: string | null
  updated_at: string | null
}

export function fetchPrintTemplate(documentType: DocumentType) {
  return api.get<PrintTemplateResponse>('/api/print-presets/', {
    params: { document_type: documentType },
  })
}

export function savePrintTemplate(documentType: DocumentType, config: PrintPresetConfig) {
  return api.put<PrintTemplateResponse>('/api/print-presets/', {
    document_type: documentType,
    config,
  })
}

export function resetPrintTemplate(documentType: DocumentType) {
  return api.delete('/api/print-presets/', {
    params: { document_type: documentType },
  })
}

export function fetchFactoryDefault(documentType: DocumentType) {
  return api.get<PrintPresetConfig>('/api/print-presets/factory-default/', {
    params: { document_type: documentType },
  })
}
