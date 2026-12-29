// The same cases as backend/tests_usability.py DiscountTests: form and server
// must show the same money.
import { describe, expect, it } from 'vitest'
import { formatCents, newQuoteLine } from './quoteLineItem'
import { quoteFigures } from './quoteTotals'

const line = (unitPrice: string, costPrice: string, quantity = '1') => ({
  ...newQuoteLine(),
  productId: 1,
  unitPrice,
  costPrice,
  quantity,
})

function money(figures: ReturnType<typeof quoteFigures>) {
  const { subtotalCents, discountCents, taxCents, totalCents, profitCents } = figures
  return [subtotalCents, discountCents, taxCents, totalCents, profitCents].map(formatCents)
}

describe('quote figures', () => {
  it('takes a percentage off before tax, rounding ties to the even halala', () => {
    // 10% of 10.05 is 1.005.
    const figures = quoteFigures([line('10.05', '4')], 'percent', '10', 1500n)
    expect(money(figures)).toEqual(['10.05', '1.00', '1.36', '10.41', '5.05'])
  })

  it('takes an amount off, and gives each line its part of it', () => {
    const items = [line('10.00', '8.00'), line('20.00', '5.00')]
    const figures = quoteFigures(items, 'amount', '10', 1500n)
    expect(money(figures)).toEqual(['30.00', '10.00', '3.00', '23.00', '7.00'])
    expect(figures.margin).toBeCloseTo(700 / 13)
    expect(figures.lines.map((l) => formatCents(l!.profitCents))).toEqual(['-1.33', '8.33'])
    expect(figures.lines.map((l) => l!.warning)).toEqual(['Below cost after the discount.', null])
  })

  it('leaves the totals alone without a discount', () => {
    for (const value of ['', '0', '   ']) {
      const figures = quoteFigures([line('10.05', '4', '3')], 'percent', value, 1500n)
      expect(money(figures)).toEqual(['30.15', '0.00', '4.52', '34.67', '18.15'])
    }
  })

  it('warns about a price below cost, and a quote that loses money', () => {
    const figures = quoteFigures([line('5', '8', '2')], '', '', 0n)
    expect(figures.lines[0]).toMatchObject({ warning: 'Sales price is below cost.' })
    expect(figures.profitCents).toBe(-600n)
  })

  it.each([
    ['percent', '100.01', 'Discount cannot exceed 100%.'],
    ['amount', '10.01', 'Discount cannot be more than the subtotal.'],
    ['percent', '-1', 'Discount cannot be negative.'],
    ['percent', '1.005', 'Discount cannot have more than 2 decimal places.'],
    ['amount', 'abc', 'Discount must be a valid number.'],
  ] as const)('refuses a %s of %s', (type, value, message) => {
    const figures = quoteFigures([line('10', '4')], type, value, 1500n)
    expect(figures.discountError).toBe(message)
    expect(figures.discountCents).toBe(0n)
  })
})
