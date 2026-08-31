import type { DocumentType } from '../../api/printTemplates'
import type { PrintViewModel } from './components/PrintDocument'

const sampleCompany: PrintViewModel['company'] = {
  name: 'Northstar Trading Co.',
  email: 'hello@northstar.example',
  phone: '+1 (555) 014-2025',
  website: 'northstar.example',
  logo: null,
  taxCode: 'TX-88421',
  commercialReg: 'CR-2025-0042',
}

const sampleCustomer: PrintViewModel['customer'] = {
  name: 'Acme Manufacturing Ltd.',
  phone: '+1 (555) 019-8842',
}

const sampleItems: PrintViewModel['items'] = [
  {
    id: 1,
    name: 'Precision sensor kit',
    description: 'High-accuracy industrial sensor kit with calibration certificate and mounting hardware.',
    quantity: 2,
    unit_price: '100.00',
    total_price: '200.00',
  },
  {
    id: 2,
    name: 'Control panel enclosure',
    description: 'Weather-resistant powder-coated enclosure for control equipment.',
    quantity: 1,
    unit_price: '275.00',
    total_price: '275.00',
  },
  {
    id: 3,
    name: 'Installation service',
    description: 'On-site installation, testing, and handover documentation.',
    quantity: 3,
    unit_price: '75.00',
    total_price: '225.00',
  },
]

const sampleTotals: NonNullable<PrintViewModel['totals']> = {
  subtotal: '700.00',
  taxLabel: 'Tax 15%',
  taxAmount: '105.00',
  total: '805.00',
}

const sampleTerms = [
  'This document is valid for 14 days after the release date.',
  'Payment is due according to the agreed commercial terms.',
]

export const sampleQuote: PrintViewModel = {
  number: 'Q-2025-0042',
  date: '2025-04-15T00:00:00Z',
  company: sampleCompany,
  customer: sampleCustomer,
  items: sampleItems,
  totals: sampleTotals,
  terms: sampleTerms,
}

export const sampleSalesOrder: PrintViewModel = {
  number: 'SO-2025-0042',
  date: '2025-04-16T00:00:00Z',
  reference: 'Quote #42',
  company: sampleCompany,
  customer: sampleCustomer,
  items: sampleItems,
  totals: sampleTotals,
  terms: ['Goods will be supplied according to the confirmed sales order.'],
}

export const sampleDeliveryNote: PrintViewModel = {
  number: 'DN-2025-0042',
  date: '2025-04-18T00:00:00Z',
  reference: 'SO-2025-0042',
  company: sampleCompany,
  customer: sampleCustomer,
  items: sampleItems.map((item) => ({
    id: item.id,
    name: item.name,
    description: item.description,
    quantity: item.quantity,
  })),
  totals: null,
  terms: [],
}

export const sampleInvoice: PrintViewModel = {
  number: 'INV-2025-0042',
  date: '2025-04-20T00:00:00Z',
  reference: 'SO-2025-0042',
  company: sampleCompany,
  customer: sampleCustomer,
  items: sampleItems,
  totals: sampleTotals,
  terms: ['Payment due within 30 days of the invoice date.'],
  paymentStatus: 'UNPAID',
}

export const SAMPLE_MODELS: Record<DocumentType, PrintViewModel> = {
  quote: sampleQuote,
  sales_order: sampleSalesOrder,
  delivery_note: sampleDeliveryNote,
  invoice: sampleInvoice,
}

export function sampleModelFor(documentType: DocumentType): PrintViewModel {
  return SAMPLE_MODELS[documentType]
}
