export type QuoteLineItem = {
  key: string
  productId: number | null
  productName: string
  description: string
  modelNumber: string
  unitPrice: string
  costPrice: string
  quantity: string
}

export const MAX_MONEY_CENTS = 9_999_999_999n
export const MAX_QUANTITY = 2_147_483_647

const STRICT_INT_RE = /^[+-]?\d+$/
const STRICT_MONEY_RE = /^[+-]?\d+(?:\.\d+)?$/

export function newQuoteLine(): QuoteLineItem {
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    productId: null,
    productName: '',
    description: '',
    modelNumber: '',
    unitPrice: '',
    costPrice: '',
    quantity: '1',
  }
}

export function parseStrictQuantity(raw: string): { value: number | null; error: string | null } {
  const text = raw.trim()
  if (!text) return { value: null, error: 'Please enter a quantity.' }
  if (!STRICT_INT_RE.test(text)) {
    return { value: null, error: 'Quantity must be a whole number.' }
  }
  const big = BigInt(text)
  if (big <= 0n) return { value: null, error: 'Quantity must be greater than zero.' }
  if (big > BigInt(MAX_QUANTITY)) {
    return { value: null, error: 'Quantity cannot exceed 2,147,483,647.' }
  }
  return { value: Number(big), error: null }
}

export function parseStrictMoneyCents(
  raw: string,
  label: string,
  allowEmptyAsZero = false,
): { cents: bigint | null; error: string | null } {
  const text = raw.trim()
  if (!text) {
    if (allowEmptyAsZero) return { cents: 0n, error: null }
    return { cents: null, error: `Please enter a ${label.toLowerCase()}.` }
  }
  if (!STRICT_MONEY_RE.test(text)) {
    return { cents: null, error: `${label} must be a valid number.` }
  }
  if (text.startsWith('-')) {
    return { cents: null, error: `${label} cannot be negative.` }
  }
  const unsigned = text.startsWith('+') ? text.slice(1) : text
  const [whole, frac = ''] = unsigned.split('.')
  if (frac.length > 2) {
    return { cents: null, error: `${label} cannot have more than 2 decimal places.` }
  }
  const cents = BigInt(whole) * 100n + BigInt(frac.padEnd(2, '0'))
  if (cents > MAX_MONEY_CENTS) {
    return { cents: null, error: `${label} cannot exceed 99,999,999.99.` }
  }
  return { cents, error: null }
}

export type LineCheck = {
  isBlank: boolean
  lineCents: bigint | null
  /** Cost of the whole line. */
  costCents: bigint | null
  /** The sales price of one is below what one costs. */
  belowCost: boolean
  quantity: number | null
  errors: string[]
}

export function checkQuoteLine(item: QuoteLineItem): LineCheck {
  const unitTrim = item.unitPrice.trim()
  const costTrim = item.costPrice.trim()
  const qtyTrim = item.quantity.trim()
  const isBlank = !item.productId && !unitTrim && (!qtyTrim || qtyTrim === '1') && !costTrim
  if (!item.productId && !unitTrim && !qtyTrim && !costTrim) {
    return { isBlank: true, lineCents: null, costCents: null, belowCost: false, quantity: null, errors: [] }
  }

  const errors: string[] = []
  if (!item.productId) errors.push('Please select a product.')

  const unit = parseStrictMoneyCents(item.unitPrice, 'Unit price', false)
  if (unit.error) errors.push(unit.error)

  const cost = parseStrictMoneyCents(item.costPrice, 'Cost price', true)
  if (cost.error) errors.push(cost.error)

  const qty = parseStrictQuantity(item.quantity)
  if (qty.error) errors.push(qty.error)

  let lineCents: bigint | null = null
  if (unit.cents !== null && qty.value !== null) {
    const total = unit.cents * BigInt(qty.value)
    if (total > MAX_MONEY_CENTS) {
      errors.push('Line total cannot exceed 99,999,999.99.')
    } else {
      lineCents = total
    }
  }
  let costCents: bigint | null = null
  if (cost.cents !== null && qty.value !== null) {
    const lineCost = cost.cents * BigInt(qty.value)
    if (lineCost > MAX_MONEY_CENTS) {
      errors.push('Line cost cannot exceed 99,999,999.99.')
    } else {
      costCents = lineCost
    }
  }
  const belowCost = unit.cents !== null && cost.cents !== null && unit.cents < cost.cents

  return { isBlank, lineCents, costCents, belowCost, quantity: qty.value, errors }
}

export function formatCents(cents: bigint): string {
  const neg = cents < 0n
  const abs = neg ? -cents : cents
  const whole = abs / 100n
  const frac = (abs % 100n).toString().padStart(2, '0')
  return `${neg ? '-' : ''}${whole.toString()}.${frac}`
}
