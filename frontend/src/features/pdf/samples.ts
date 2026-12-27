// Made-up documents for the template editor's preview.
import type { DocumentType } from '../../api/printTemplates'
import type { PdfDocumentItem, PdfDocumentModel } from './types'

// name, model number, manufacturer, quantity, unit price, line total
const ROWS: [string, string, string, number, string, string][] = [
  ['Temperature and humidity sensor', 'TH-220', 'Sensata', 12, '185.00', '2220.00'],
  ['Programmable logic controller, 24 I/O', 'PLC-24R', 'Delta', 2, '1240.00', '2480.00'],
  ['لوحة تحكم صناعية بشاشة لمس ٧ بوصة', 'HMI-07', 'Weintek', 2, '960.00', '1920.00'],
  ['Weatherproof enclosure, IP66, 400 × 300 mm', 'EN-4030', 'Rittal', 3, '275.00', '825.00'],
  ['Shielded signal cable, 2 × 0.75 mm², 100 m roll', 'CB-2075', 'LAPP', 4, '310.00', '1240.00'],
  ['DIN rail power supply, 24 V DC, 5 A', 'PS-24-5', 'Mean Well', 3, '145.00', '435.00'],
  ['Miniature circuit breaker, 16 A', 'MCB-C16', 'Schneider', 24, '18.50', '444.00'],
  ['Installation, testing and handover', 'SRV-INST', '', 1, '1500.00', '1500.00'],
]

const ITEMS: PdfDocumentItem[] = ROWS.map(
  ([name, modelNumber, manufacturer, quantity, unitPrice, totalPrice], index) => ({
    id: index + 1,
    name,
    modelNumber,
    manufacturer,
    quantity,
    unitPrice,
    totalPrice,
  }),
)

const BASE: Omit<PdfDocumentModel, 'documentType' | 'number' | 'references'> = {
  date: '2026-03-14',
  company: {
    name: 'Northstar Trading Co.',
    email: 'sales@northstar.example',
    phone: '+966 12 555 0142',
    website: 'www.northstar.example',
    address: '100 Example Street, Business District\nRiyadh 12345, Saudi Arabia',
    taxCode: '300000000000003',
    commercialRegistration: '1000000000',
    logoUrl: null,
  },
  customer: { name: 'Acme Industrial Services Ltd.', phone: '+966 55 019 8842' },
  items: ITEMS,
  totals: { subtotal: '11064.00', taxLabel: 'VAT 15%', taxAmount: '1659.60', total: '12723.60' },
  payment: null,
  companyTerms: 'Goods remain the property of the seller until paid for in full.',
  receivedBy: '',
}

const SAMPLES: Record<DocumentType, PdfDocumentModel> = {
  quote: { ...BASE, documentType: 'quote', number: '1042', references: [] },
  sales_order: {
    ...BASE,
    documentType: 'sales_order',
    number: 'SO-2026-0042',
    references: ['Quote 1042'],
  },
  delivery_note: {
    ...BASE,
    documentType: 'delivery_note',
    number: 'DN-2026-0042',
    references: ['SO-2026-0042'],
    items: ITEMS.map(({ id, name, modelNumber, manufacturer, quantity }) => ({
      id,
      name,
      modelNumber,
      manufacturer,
      quantity,
    })),
    totals: null,
    companyTerms: '',
  },
  invoice: {
    ...BASE,
    documentType: 'invoice',
    number: 'INV-2026-0042',
    references: ['SO-2026-0042', 'DN-2026-0042'],
    payment: { status: 'unpaid', method: '', reference: '', paidAt: null },
  },
}

/** A realistic model of the given type. */
export function sampleModelFor(documentType: DocumentType): PdfDocumentModel {
  return structuredClone(SAMPLES[documentType])
}
