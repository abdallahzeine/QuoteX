import { describe, expect, it } from 'vitest'
import type { Company } from '../../../api/companies'
import type { DeliveryNoteDetail } from '../../../api/deliveryNotes'
import type { InvoiceDetail } from '../../../api/invoices'
import type { QuoteDetail } from '../../../api/quotes'
import type { SalesOrderDetail } from '../../../api/salesOrders'
import {
  deliveryNoteToPdfModel,
  invoiceToPdfModel,
  quoteToPdfModel,
  salesOrderToPdfModel,
} from '.'

const company: Company = {
  id: 1,
  name: 'Full Co',
  email: 'full@example.com',
  phone: '111',
  tax_code: 'TAX1',
  commercial_registration: 'CR1',
  terms: '  Company terms  ',
  street: 'King Road',
  building: '35',
  area: 'Center',
  post_code: '12345',
  add_no: '7',
  country: 'Saudi Arabia',
  city: 'Riyadh',
  short_address: 'ABCD1234',
  website: 'https://full.example',
  logo: '/media/company_logos/a.gif',
  is_active: true,
}

const brief = {
  id: 1,
  name: 'Brief Co',
  email: 'brief@example.com',
  phone: '222',
  tax_code: 'TAX2',
  city: 'Jeddah',
  full_address: 'Somewhere, Jeddah',
}

const product = { id: 1, name: 'Sensor', model_number: 'S-1', manfacturer: 'Acme' }
const customer = { id: 2, name: 'Customer', phone: '333' }
const priced = {
  tax_profile: { id: 1, name: 'VAT', rate: '0.1500', percentage: 15 },
  tax_rate: '0.0000',
  effective_tax_rate: '0.1500',
  effective_tax_rate_percentage: 15.000000000000002,
  tax_display_name: 'VAT',
  subtotal: '100.00',
  tax_amount: '15.00',
  total: '115.00',
}
const item = { id: 9, product, unit_price: '50.00', quantity: 2, total_price: '100.00' }

const quote = {
  ...priced,
  id: 42,
  customer,
  company: brief,
  quote_date: '2026-03-14T10:00:00Z',
  created_at: '2026-03-15T10:00:00Z',
  items: [item],
} as unknown as QuoteDetail

const order = {
  ...priced,
  id: 3,
  order_number: 'SO-3',
  quote: { id: 42 },
  customer,
  company: brief,
  created_at: '2026-03-16T10:00:00Z',
  items: [item],
} as unknown as SalesOrderDetail

const note = {
  id: 4,
  delivery_number: 'DN-4',
  sales_order: { id: 3, order_number: 'SO-3' },
  quote: { id: 42 },
  customer,
  company: brief,
  created_at: '2026-03-17T10:00:00Z',
  received_by: 'Sam',
  items: [{ id: 9, product, quantity: 2 }],
} as unknown as DeliveryNoteDetail

const invoice = {
  ...priced,
  id: 5,
  invoice_number: 'INV-5',
  sales_order: { id: 3, order_number: 'SO-3' },
  quote: { id: 42 },
  delivery_note: { id: 4, delivery_number: 'DN-4' },
  customer,
  company: brief,
  status: 'paid',
  paid_at: '2026-03-20T10:00:00Z',
  payment_method: 'Cash',
  payment_reference: 'R-1',
  created_at: '2026-03-18T10:00:00Z',
  items: [item],
} as unknown as InvoiceDetail

describe('adapters', () => {
  it('maps a quote, numbered by its bare id', () => {
    expect(quoteToPdfModel(quote, company)).toEqual({
      documentType: 'quote',
      number: '42',
      date: '2026-03-14T10:00:00Z',
      references: [],
      company: {
        name: 'Full Co',
        email: 'full@example.com',
        phone: '111',
        website: 'https://full.example',
        address: '35 King Road, Center, Add. no. 7\nRiyadh 12345, Saudi Arabia\nABCD1234',
        taxCode: 'TAX1',
        commercialRegistration: 'CR1',
        logoUrl: '/media/company_logos/a.gif',
      },
      customer: { name: 'Customer', phone: '333' },
      items: [
        {
          id: 9,
          name: 'Sensor',
          modelNumber: 'S-1',
          manufacturer: 'Acme',
          quantity: 2,
          unitPrice: '50.00',
          totalPrice: '100.00',
        },
      ],
      totals: { subtotal: '100.00', taxLabel: 'VAT 15%', taxAmount: '15.00', total: '115.00' },
      payment: null,
      companyTerms: 'Company terms',
      receivedBy: '',
    })
  })

  it('falls back to the brief company on the document', () => {
    const model = quoteToPdfModel(quote, null)
    expect(model.company).toEqual({
      name: 'Brief Co',
      email: 'brief@example.com',
      phone: '222',
      website: '',
      address: 'Somewhere, Jeddah',
      taxCode: 'TAX2',
      commercialRegistration: '',
      logoUrl: null,
    })
    expect(model.companyTerms).toBe('')
  })

  it('copes with a document that has no company at all', () => {
    const model = quoteToPdfModel({ ...quote, company: null }, null)
    expect(model.company.name).toBe('')
    expect(model.company.address).toBe('')
  })

  it('references where each document came from', () => {
    expect(salesOrderToPdfModel(order, company).references).toEqual(['Quote 42'])
    expect(deliveryNoteToPdfModel(note, company).references).toEqual(['SO-3'])
    expect(deliveryNoteToPdfModel({ ...note, sales_order: null }, company).references).toEqual([
      'Quote 42',
    ])
    expect(invoiceToPdfModel(invoice, company).references).toEqual(['SO-3', 'DN-4'])
    expect(
      invoiceToPdfModel({ ...invoice, sales_order: null, delivery_note: null }, company).references,
    ).toEqual(['Quote 42'])
  })

  it('leaves prices and totals off a delivery note and keeps the receiver', () => {
    const model = deliveryNoteToPdfModel(note, company)
    expect(model.totals).toBeNull()
    expect(model.items[0]).not.toHaveProperty('unitPrice')
    expect(model.receivedBy).toBe('Sam')
  })

  it('carries the payment of an invoice', () => {
    expect(invoiceToPdfModel(invoice, company).payment).toEqual({
      status: 'paid',
      method: 'Cash',
      reference: 'R-1',
      paidAt: '2026-03-20T10:00:00Z',
    })
  })

  it.each([
    [{}, 'VAT 15%'],
    [{ tax_profile: null, tax_display_name: 'Manual Rate (5.00%)', effective_tax_rate_percentage: 5 }, '5%'],
    [{ tax_display_name: 'Manual Rate (7.5000%)', effective_tax_rate_percentage: 7.5 }, '7.5%'],
    [{ tax_display_name: 'Zero rated', effective_tax_rate_percentage: 0 }, 'Zero rated 0%'],
    [{ tax_profile: null, tax_display_name: 'Manual Rate (0.00%)', effective_tax_rate_percentage: 0 }, null],
  ])('words the tax of %o as %s', (change, label) => {
    expect(quoteToPdfModel({ ...quote, ...change }, null).totals?.taxLabel).toBe(label)
  })
})
