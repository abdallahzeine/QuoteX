// Fixtures shared by the PDF UI tests. The engine and pdf.js are mocked there.

import { vi } from 'vitest'
import type {
  DocumentType,
  TemplateConfig,
  TemplateFieldId,
  TemplateResponse,
} from '../../../api/printTemplates'
import type { PdfDocumentModel } from '../types'

const FIELD_IDS: TemplateFieldId[] = [
  'company.name',
  'company.email',
  'company.phone',
  'company.website',
  'company.logo',
  'company.address',
  'company.tax_code',
  'company.commercial_registration',
  'customer.name',
  'customer.phone',
  'doc.title',
  'doc.number',
  'doc.date',
  'doc.due_date',
  'doc.reference',
  'doc.page_number',
  'totals.subtotal',
  'totals.tax',
  'totals.total',
  'payment.method',
  'payment.reference',
  'payment.paid_date',
]

export function testConfig(documentType: DocumentType = 'quote'): TemplateConfig {
  return {
    version: 2,
    document_type: documentType,
    title: 'Quotation',
    number_label: 'Quote no.',
    sections: (
      [
        'header',
        'customer',
        'items',
        'totals',
        'payment_status',
        'terms',
        'signature',
        'footer',
      ] as const
    ).map((id) => ({
      id,
      visible: true,
      ...(id === 'customer' ? { label: 'Prepared for' } : {}),
    })),
    fields: Object.fromEntries(
      FIELD_IDS.map((id) => [id, { visible: true, label: null }]),
    ) as TemplateConfig['fields'],
    item_columns: [
      { id: 'index', visible: true, label: '#' },
      { id: 'name', visible: true, label: 'Item' },
      { id: 'quantity', visible: true, label: 'Qty' },
    ],
    custom_blocks: [],
    style: {
      theme: 'modern',
      accent_color: null,
      font: 'theme',
      page_size: 'a4',
      density: 'comfortable',
      table_style: 'line',
      header_layout: 'logo-left',
      logo_size: 'medium',
      running_header: true,
    },
    currency: '',
    due_days: 14,
    terms_text: 'Valid for {days} days.',
    footer_text: '',
    watermark: '',
    signature_labels: ['Received by', 'Signature', 'Date'],
  }
}

export function testResponse(config: TemplateConfig, customized = false): TemplateResponse {
  return {
    document_type: config.document_type,
    config,
    is_factory: !customized,
    config_version: 2,
    id: customized ? 1 : null,
    created_at: customized ? '2026-04-01T00:00:00Z' : null,
    updated_at: customized ? '2026-04-01T00:00:00Z' : null,
  }
}

export function testModel(documentType: DocumentType = 'quote'): PdfDocumentModel {
  return {
    documentType,
    number: 'Q-1',
    date: '2026-04-01',
    references: [],
    company: {
      name: 'Northstar',
      email: '',
      phone: '',
      website: '',
      address: '',
      taxCode: '',
      commercialRegistration: '',
      logoUrl: null,
    },
    customer: { name: 'Acme', phone: '' },
    items: [],
    totals: null,
    payment: null,
    companyTerms: '',
    receivedBy: '',
  }
}

/** Stands in for pdf.js: a document of `pages` blank pages. */
export function fakePdfjs(pages = 2) {
  return {
    getDocument: vi.fn(() => ({
      promise: Promise.resolve({
        numPages: pages,
        getPage: async () => ({
          getViewport: ({ scale }: { scale: number }) => ({
            width: 600 * scale,
            height: 800 * scale,
          }),
          render: () => ({ promise: Promise.resolve(), cancel: () => {} }),
        }),
      }),
      destroy: async () => {},
    })),
  }
}
