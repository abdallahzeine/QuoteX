// Names and choices the editor offers for each part of a template.

import type {
  DocumentType,
  TemplateBlockPlacement,
  TemplateFieldId,
  TemplateItemColumnId,
  TemplateSectionId,
  TemplateStyle,
  TemplateThemeId,
} from '../../../api/printTemplates'

export const DOCUMENT_TYPES: { value: DocumentType; label: string }[] = [
  { value: 'quote', label: 'Quote' },
  { value: 'sales_order', label: 'Sales Order' },
  { value: 'delivery_note', label: 'Delivery Note' },
  { value: 'invoice', label: 'Invoice' },
]

export function documentName(documentType: DocumentType) {
  return DOCUMENT_TYPES.find((entry) => entry.value === documentType)?.label ?? documentType
}

export const COLUMN_NAMES: Record<TemplateItemColumnId, string> = {
  index: 'Row number',
  name: 'Item name',
  model_number: 'Model number',
  manufacturer: 'Manufacturer',
  quantity: 'Quantity',
  unit_price: 'Unit price',
  total_price: 'Line total',
}

export const COLUMN_HEADERS: Record<TemplateItemColumnId, string> = {
  index: '#',
  name: 'Item',
  model_number: 'Model no.',
  manufacturer: 'Manufacturer',
  quantity: 'Qty',
  unit_price: 'Unit price',
  total_price: 'Total',
}

export const SECTIONS: Record<
  TemplateSectionId,
  { name: string; description: string; headingHint: string }
> = {
  header: {
    name: 'Header',
    description: 'Company, document title, number and dates',
    headingHint: 'No heading',
  },
  customer: { name: 'Customer', description: 'Who the document is for', headingHint: 'No heading' },
  items: { name: 'Items table', description: 'The line items', headingHint: 'No heading' },
  totals: { name: 'Totals', description: 'Subtotal, tax and total', headingHint: 'No heading' },
  payment_status: {
    name: 'Payment status',
    description: 'Paid or unpaid, with payment details',
    headingHint: 'Payment status',
  },
  terms: {
    name: 'Terms',
    description: 'Company terms and the terms text',
    headingHint: 'Terms and conditions',
  },
  signature: { name: 'Signature', description: 'Lines to sign on', headingHint: 'No heading' },
  footer: {
    name: 'Footer',
    description: 'Always at the bottom of every page. Its heading prints above the footer text.',
    headingHint: 'No heading',
  },
}

type FieldOption = {
  id: TemplateFieldId
  name: string
  /** What the label box shows while empty; null when the field has no label box. */
  labelHint: string | null
}

const field = (id: TemplateFieldId, name: string, labelHint: string | null = 'No label') => ({
  id,
  name,
  labelHint,
})

export const FIELD_GROUPS: { title: string; fields: FieldOption[] }[] = [
  {
    title: 'Company',
    fields: [
      field('company.logo', 'Logo', 'No caption'),
      field('company.name', 'Company name'),
      field('company.address', 'Company address'),
      field('company.email', 'Company email'),
      field('company.phone', 'Company phone'),
      field('company.website', 'Company website'),
      field('company.tax_code', 'Tax registration'),
      field('company.commercial_registration', 'Commercial registration'),
    ],
  },
  {
    title: 'Document',
    fields: [
      field('doc.title', 'Document title', 'No line above the title'),
      // Its label is the template's number label, edited above.
      field('doc.number', 'Document number', null),
      field('doc.date', 'Issue date'),
      field('doc.due_date', 'Due date'),
      field('doc.reference', 'Reference'),
      field('doc.page_number', 'Page number', 'Page'),
    ],
  },
  {
    title: 'Customer',
    fields: [field('customer.name', 'Customer name'), field('customer.phone', 'Customer phone')],
  },
  {
    title: 'Totals',
    fields: [
      field('totals.subtotal', 'Subtotal'),
      field('totals.tax', 'Tax'),
      field('totals.total', 'Total'),
    ],
  },
  {
    title: 'Payment',
    fields: [
      field('payment.method', 'Payment method'),
      field('payment.reference', 'Payment reference'),
      field('payment.paid_date', 'Paid date'),
    ],
  },
]

export const PLACEMENTS: { value: TemplateBlockPlacement; label: string }[] = [
  { value: 'header_after', label: 'After header' },
  { value: 'customer_after', label: 'After customer' },
  { value: 'items_after', label: 'After items table' },
  { value: 'totals_after', label: 'After totals' },
  { value: 'terms_before', label: 'Before terms' },
  { value: 'terms_after', label: 'After terms' },
]

export const THEMES: { value: TemplateThemeId; label: string }[] = [
  { value: 'modern', label: 'Modern' },
  { value: 'professional', label: 'Professional' },
  { value: 'corporate', label: 'Corporate' },
  { value: 'executive', label: 'Executive' },
  { value: 'elegant', label: 'Elegant' },
  { value: 'minimal', label: 'Minimal' },
  { value: 'blueprint', label: 'Blueprint' },
  { value: 'forest', label: 'Forest' },
  { value: 'vivid', label: 'Vivid' },
]

type Choice<Key extends keyof TemplateStyle> = { value: TemplateStyle[Key]; label: string }

export const STYLE_CHOICES: {
  font: Choice<'font'>[]
  page_size: Choice<'page_size'>[]
  density: Choice<'density'>[]
  table_style: Choice<'table_style'>[]
  header_layout: Choice<'header_layout'>[]
  logo_size: Choice<'logo_size'>[]
} = {
  font: [
    { value: 'theme', label: 'Theme font' },
    { value: 'sans', label: 'Sans serif' },
    { value: 'serif', label: 'Serif' },
  ],
  page_size: [
    { value: 'a4', label: 'A4' },
    { value: 'letter', label: 'US Letter' },
  ],
  density: [
    { value: 'compact', label: 'Compact' },
    { value: 'comfortable', label: 'Comfortable' },
    { value: 'spacious', label: 'Spacious' },
  ],
  table_style: [
    { value: 'line', label: 'Lines' },
    { value: 'grid', label: 'Grid' },
    { value: 'minimal', label: 'Minimal' },
    { value: 'striped', label: 'Striped' },
    { value: 'bordered', label: 'Bordered' },
    { value: 'primary-header', label: 'Coloured header' },
  ],
  header_layout: [
    { value: 'logo-left', label: 'Logo on the left' },
    { value: 'logo-right', label: 'Logo on the right' },
    { value: 'centered', label: 'Centred' },
  ],
  logo_size: [
    { value: 'small', label: 'Small' },
    { value: 'medium', label: 'Medium' },
    { value: 'large', label: 'Large' },
  ],
}

export const LIMITS = {
  label: 80,
  blockTitle: 120,
  blockContent: 2000,
  blocks: 8,
  currency: 8,
  dueDays: 365,
  terms: 2000,
  footer: 200,
  watermark: 40,
  signatureLabels: 4,
}
