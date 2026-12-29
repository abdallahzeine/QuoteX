// Made-up documents for the template editor's preview.
import type { DocumentType } from '../../api/printTemplates'
import type { PdfDocumentItem, PdfDocumentModel } from './types'

// name, description, model number, manufacturer, quantity, unit price, line total
const ROWS: [string, string, string, string, number, string, string][] = [
  ['Temperature and humidity sensor', 'Wall mounted, 4-20 mA output, with a display', 'TH-220', 'Sensata', 12, '185.00', '2220.00'],
  ['Programmable logic controller, 24 I/O', '16 digital inputs and 8 relay outputs.\nEthernet and RS-485 ports.', 'PLC-24R', 'Delta', 2, '1240.00', '2480.00'],
  ['لوحة تحكم صناعية بشاشة لمس ٧ بوصة', 'شاشة ملونة مع منفذ شبكة وذاكرة داخلية', 'HMI-07', 'Weintek', 2, '960.00', '1920.00'],
  ['Weatherproof enclosure, IP66, 400 × 300 mm', 'Powder coated steel with a mounting plate and two keys', 'EN-4030', 'Rittal', 3, '275.00', '825.00'],
  ['Shielded signal cable, 2 × 0.75 mm², 100 m roll', 'Tinned copper braid, grey sheath', 'CB-2075', 'LAPP', 4, '310.00', '1240.00'],
  ['DIN rail power supply, 24 V DC, 5 A', 'Universal input, short circuit protected', 'PS-24-5', 'Mean Well', 3, '145.00', '435.00'],
  ['Miniature circuit breaker, 16 A', 'Single pole, C curve', 'MCB-C16', 'Schneider', 24, '18.50', '444.00'],
  ['Installation, testing and handover', 'Installation, testing and handover', 'SRV-INST', '', 1, '1500.00', '1500.00'],
]

const ITEMS: PdfDocumentItem[] = ROWS.map(
  ([name, description, modelNumber, manufacturer, quantity, unitPrice, totalPrice], index) => ({
    id: index + 1,
    name,
    description,
    modelNumber,
    manufacturer,
    quantity,
    unitPrice,
    totalPrice,
  }),
)

const BASE: Omit<PdfDocumentModel, 'documentType' | 'number' | 'reference'> = {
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
  totals: {
    subtotal: '11064.00',
    discount: { detail: '5%', amount: '553.20', netSubtotal: '10510.80' },
    taxLabel: 'VAT 15%',
    taxAmount: '1576.62',
    total: '12087.42',
  },
  companyTerms: 'Goods remain the property of the seller until paid for in full.',
  receivedBy: '',
}

const SAMPLES: Record<DocumentType, PdfDocumentModel> = {
  quote: { ...BASE, documentType: 'quote', number: '1042', reference: '' },
  delivery_note: {
    ...BASE,
    documentType: 'delivery_note',
    number: 'DN-2026-0042',
    reference: 'Quote 1042',
    items: ITEMS.map(({ id, name, description, modelNumber, manufacturer, quantity }) => ({
      id,
      name,
      description,
      modelNumber,
      manufacturer,
      quantity,
    })),
    totals: null,
    companyTerms: '',
    receivedBy: 'Sami Noor',
  },
}

/** A realistic model of the given type. */
export function sampleModelFor(documentType: DocumentType): PdfDocumentModel {
  return structuredClone(SAMPLES[documentType])
}
