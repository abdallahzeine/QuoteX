import { describe, expect, it } from 'vitest'
import { formatDate as appFormatDate } from '../../../shared/format'
import { formatDate, formatDateAfter, formatMoney, formatQuantity } from './format'

describe('money', () => {
  it.each([
    ['0', '0.00'],
    ['1234.5', '1,234.50'],
    ['1234567.891', '1,234,567.89'],
    ['1.005', '1.01'],
    ['2.675', '2.68'],
    ['999999.999', '1,000,000.00'],
    ['9007199254740993.10', '9,007,199,254,740,993.10'],
    ['-1234.50', '-1,234.50'],
    ['-0.001', '0.00'],
    ['.5', '0.50'],
    ['  12 ', '12.00'],
  ])('formats %s as %s', (value, shown) => expect(formatMoney(value)).toBe(shown))

  it.each(['', '-', 'n/a', '1,5', '1e3'])('leaves %o as it is', (value) =>
    expect(formatMoney(value)).toBe(value),
  )

  it('separates thousands in quantities', () => {
    expect(formatQuantity(1000000)).toBe('1,000,000')
    expect(formatQuantity(2.5)).toBe('2.5')
  })
})

describe('dates', () => {
  it('formats a day without depending on the locale', () => {
    expect(formatDate('2026-03-04')).toBe('4 Mar 2026')
    expect(formatDate(null)).toBe('')
    expect(formatDate('soon')).toBe('soon')
  })

  it('adds days across months and years', () => {
    expect(formatDateAfter('2026-12-25', 14)).toBe('8 Jan 2027')
    expect(formatDateAfter('2028-02-28', 1)).toBe('29 Feb 2028')
    expect(formatDateAfter(null, 3)).toBe('')
  })

  it('matches the app calendar day for bare dates and midnight timestamps, and crosses DST cleanly', () => {
    for (const iso of ['2026-03-07', '2026-03-08', '2026-11-01', '2026-03-07T23:59:59Z', '2026-03-08T00:00:01Z']) {
      const bare = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
      const local = bare ? new Date(Number(bare[1]), Number(bare[2]) - 1, Number(bare[3])) : new Date(iso)
      const dayNum = String(local.getDate())
      expect(formatDate(iso)).toMatch(new RegExp(`^${dayNum} `))
      expect(appFormatDate(iso, 'short')).toContain(dayNum)
    }
    // Spring-forward and fall-back transitions must advance by exact calendar days.
    expect(formatDateAfter('2026-03-07', 1)).toBe('8 Mar 2026')
    expect(formatDateAfter('2026-03-07', 14)).toBe('21 Mar 2026')
    expect(formatDateAfter('2026-10-31', 1)).toBe('1 Nov 2026')
    expect(formatDateAfter('2026-10-31', 14)).toBe('14 Nov 2026')
  })
})
