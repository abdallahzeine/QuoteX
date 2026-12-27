import { describe, expect, it } from 'vitest'
import { factoryConfig } from '../testing'
import { sampleModelFor } from '../samples'
import { pdfFileName } from './fileName'

const name = (title: string, number: string, customer: string) =>
  pdfFileName({
    config: { ...factoryConfig('quote'), title },
    model: { ...sampleModelFor('quote'), number, customer: { name: customer, phone: '' } },
  })

describe('pdfFileName', () => {
  it('joins the title, number and customer', () => {
    expect(name('Quotation', '42', 'Acme Ltd')).toBe('Quotation-42-Acme Ltd.pdf')
  })

  it('removes what Windows forbids and keeps Arabic', () => {
    expect(name('Quote', 'A/1', 'المنازل <الذكي>: "X" | ?*\\')).toBe('Quote-A 1-المنازل الذكي X.pdf')
  })

  it('drops control and text-reordering characters and trailing dots', () => {
    expect(name('Invoice', 'INV-1', 'Bad\u202ename\u0007. ')).toBe('Invoice-INV-1-Bad name.pdf')
  })

  it('leaves out empty parts and limits long ones', () => {
    expect(name('', '7', '')).toBe('7.pdf')
    expect(name('', '', '...')).toBe('document.pdf')
    expect(name('Q', '1', 'x'.repeat(300))).toBe(`Q-1-${'x'.repeat(60)}.pdf`)
  })
})
