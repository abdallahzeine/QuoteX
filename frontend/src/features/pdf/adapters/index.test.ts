import { describe, expect, it } from 'vitest'
import type { DeliveryNoteDetail } from '../../../api/deliveryNotes'
import type { QuoteCompany, QuoteDetail } from '../../../api/quotes'
import { deliveryNoteToPdfModel, quoteToPdfModel } from '.'

const storedCompany: QuoteCompany = {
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
  full_address: '35, King Road, Center, Riyadh, 12345, Saudi Arabia',
  logo: '/media/company_logos/a.gif',
}

const briefOnlyCompany: QuoteCompany = {
  id: 1,
  name: 'Brief Co',
  email: 'brief@example.com',
  phone: '222',
  tax_code: 'TAX2',
  commercial_registration: '',
  terms: '',
  street: '',
  building: '',
  area: '',
  post_code: '',
  add_no: '',
  country: '',
  city: 'Jeddah',
  short_address: '',
  website: '',
  full_address: 'Somewhere, Jeddah',
  logo: null,
}

const product = {
  id: 1,
  name: 'Sensor',
  description: 'Reads heat\nand humidity',
  model_number: 'S-1',
  manfacturer: 'Acme',
}
const customer = { id: 2, name: 'Customer', phone: '333' }
const priced = {
  tax_profile: { id: 1, name: 'VAT', rate: '0.1500', percentage: 15 },
  tax_rate: '0.1500',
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
  company: storedCompany,
  quote_date: '2026-03-14T10:00:00Z',
  created_at: '2026-03-15T10:00:00Z',
  updated_at: '2026-03-15T10:00:00Z',
  items: [item],
} as unknown as QuoteDetail

const note = {
  id: 4,
  delivery_number: 'DN-4',
  quote: { id: 42 },
  customer,
  company: storedCompany,
  created_at: '2026-03-17T10:00:00Z',
  received_by: 'Sam',
  items: [{ id: 9, product, quantity: 2 }],
} as unknown as DeliveryNoteDetail

describe('adapters', () => {
  it('maps a quote using its stored company snapshot and live logo', () => {
    expect(quoteToPdfModel(quote)).toEqual({
      documentType: 'quote',
      number: '42',
      date: '2026-03-14T10:00:00Z',
      reference: '',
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
          description: 'Reads heat\nand humidity',
          modelNumber: 'S-1',
          manufacturer: 'Acme',
          quantity: 2,
          unitPrice: '50.00',
          totalPrice: '100.00',
        },
      ],
      totals: {
        subtotal: '100.00',
        discount: null,
        taxLabel: 'VAT 15%',
        taxAmount: '15.00',
        total: '115.00',
      },
      companyTerms: 'Company terms',
      receivedBy: '',
    })
  })

  it('falls back to full_address when structured address parts are empty', () => {
    const model = quoteToPdfModel({ ...quote, company: briefOnlyCompany })
    expect(model.company).toEqual({
      name: 'Brief Co',
      email: 'brief@example.com',
      phone: '222',
      website: '',
      address: 'Jeddah',
      taxCode: 'TAX2',
      commercialRegistration: '',
      logoUrl: null,
    })
    expect(model.companyTerms).toBe('')
  })

  it('copes with a document that has no company at all', () => {
    const model = quoteToPdfModel({ ...quote, company: null })
    expect(model.company.name).toBe('')
    expect(model.company.address).toBe('')
  })

  it('references the quote a delivery note came from', () => {
    expect(deliveryNoteToPdfModel(note).reference).toBe('Quote 42')
  })

  it('leaves prices and totals off a delivery note and keeps the receiver', () => {
    const model = deliveryNoteToPdfModel(note)
    expect(model.totals).toBeNull()
    expect(model.items[0]).not.toHaveProperty('unitPrice')
    expect(model.receivedBy).toBe('Sam')
  })

  it('carries a discount, as typed, and never cost or profit', () => {
    const discounted = {
      ...quote,
      discount_type: 'percent' as const,
      discount_value: '10.00',
      discount_amount: '20.00',
      net_subtotal: '180.00',
    }
    expect(quoteToPdfModel(discounted).totals?.discount).toEqual({
      detail: '10%',
      amount: '20.00',
      netSubtotal: '180.00',
    })
    expect(
      quoteToPdfModel({ ...discounted, discount_type: 'amount' }).totals?.discount?.detail,
    ).toBeNull()
    expect(quoteToPdfModel(quote).totals?.discount).toBeNull()
    expect(JSON.stringify(quoteToPdfModel(discounted))).not.toMatch(/cost|profit|margin/i)
  })

  it('dates a delivered note by its delivery, and any other by its creation', () => {
    const delivery_date = '2026-03-20T09:00:00Z'
    const delivered = { ...note, status: 'delivered', delivery_date }
    expect(deliveryNoteToPdfModel(delivered).date).toBe(delivery_date)
    expect(deliveryNoteToPdfModel({ ...delivered, status: 'pending' }).date).toBe(note.created_at)
    expect(deliveryNoteToPdfModel({ ...delivered, delivery_date: null }).date).toBe(note.created_at)
  })

  it.each([
    [{}, 'VAT 15%'],
    [{ tax_profile: null, tax_display_name: 'VAT', effective_tax_rate_percentage: 15 }, 'VAT 15%'],
    [{ tax_profile: null, tax_display_name: 'Manual Rate (5.00%)', effective_tax_rate_percentage: 5 }, '5%'],
    [{ tax_display_name: 'Manual Rate (7.5000%)', effective_tax_rate_percentage: 7.5 }, '7.5%'],
    [{ tax_display_name: 'Zero rated', effective_tax_rate_percentage: 0 }, 'Zero rated 0%'],
    [{ tax_profile: null, tax_display_name: 'Manual Rate (0.00%)', effective_tax_rate_percentage: 0 }, null],
  ])('words the tax of %o as %s', (change, label) => {
    expect(quoteToPdfModel({ ...quote, ...change }).totals?.taxLabel).toBe(label)
  })
})
