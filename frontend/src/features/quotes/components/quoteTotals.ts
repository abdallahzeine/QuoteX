// The server's money rules in whole halalas, so the form shows exactly what
// will be saved: exact arithmetic, ties rounded to the even halala.
import type { DiscountType } from '../../../api/quotes'
import { checkQuoteLine, parseStrictMoneyCents, type QuoteLineItem } from './quoteLineItem'

function roundHalfEven(value: bigint, divisor: bigint): bigint {
  const abs = value < 0n ? -value : value
  let quotient = abs / divisor
  const twice = (abs % divisor) * 2n
  if (twice > divisor || (twice === divisor && quotient % 2n === 1n)) quotient += 1n
  return value < 0n ? -quotient : quotient
}

/** Hundredths of a percent: 1525 for 15.25%. */
export function basisPoints(percentage: number): bigint {
  return BigInt(Math.round(percentage * 100))
}

/** The money a typed discount takes off, or why it cannot. */
function discountCents(type: DiscountType, value: string, subtotalCents: bigint) {
  if (!type || !value.trim()) return { cents: 0n, error: null }
  // Hundredths of a percent, or halalas: both have at most 2 decimals.
  const typed = parseStrictMoneyCents(value, 'Discount')
  if (typed.cents === null) return { cents: 0n, error: typed.error }
  if (type === 'percent') {
    if (typed.cents > 10_000n) return { cents: 0n, error: 'Discount cannot exceed 100%.' }
    return { cents: roundHalfEven(subtotalCents * typed.cents, 10_000n), error: null }
  }
  if (typed.cents > subtotalCents) {
    return { cents: 0n, error: 'Discount cannot be more than the subtotal.' }
  }
  return { cents: typed.cents, error: null }
}

/** Profit as a percentage of cost, 0 when there is no cost. */
const margin = (profit: bigint, cost: bigint) =>
  cost > 0n ? (Number(profit) / Number(cost)) * 100 : 0

export type LineProfit = { profitCents: bigint; margin: number; warning: string | null }

/** Everything the quote form shows while typing. */
export function quoteFigures(
  items: QuoteLineItem[],
  discountType: DiscountType,
  discountValue: string,
  taxBasisPoints: bigint,
) {
  const checks = items.map(checkQuoteLine)
  const subtotalCents = checks.reduce((sum, check) => sum + (check.lineCents ?? 0n), 0n)
  const discount = discountCents(discountType, discountValue, subtotalCents)

  // Each line's part of the discount; the parts add up to the whole.
  let running = 0n
  let taken = 0n
  let costTotal = 0n
  const lines = checks.map((check): LineProfit | null => {
    if (check.lineCents === null) return null
    running += check.lineCents
    const upTo = subtotalCents ? roundHalfEven(discount.cents * running, subtotalCents) : taken
    const share = upTo - taken
    taken = upTo
    if (check.costCents === null) return null
    costTotal += check.costCents
    const profitCents = check.lineCents - share - check.costCents
    return {
      profitCents,
      margin: margin(profitCents, check.costCents),
      warning: check.belowCost
        ? 'Sales price is below cost.'
        : profitCents < 0n
          ? 'Below cost after the discount.'
          : null,
    }
  })

  const netCents = subtotalCents - discount.cents
  const tax = netCents * taxBasisPoints
  const profitCents = netCents - costTotal
  return {
    subtotalCents,
    discountCents: discount.cents,
    discountError: discount.error,
    taxCents: roundHalfEven(tax, 10_000n),
    totalCents: roundHalfEven(netCents * 10_000n + tax, 10_000n),
    profitCents,
    margin: margin(profitCents, costTotal),
    /** By position in `items`; null until the line is complete. */
    lines,
  }
}

export type QuoteFigures = ReturnType<typeof quoteFigures>
