/** A number with two decimals, without the currency. */
export function formatMoney(value: string | number): string {
  const n = typeof value === 'number' ? value : parseFloat(value)
  return Number.isFinite(n) ? n.toFixed(2) : String(value)
}

/** An amount in the app's currency: "SAR 23.00", "-SAR 5.00". */
export function formatPrice(value: string | number): string {
  const amount = formatMoney(value)
  // The no-break space keeps the currency and the number on one line.
  return amount.startsWith('-') ? `-SAR\u00a0${amount.slice(1)}` : `SAR\u00a0${amount}`
}

type DateStyle = 'short' | 'long'

/**
 * Format ISO date strings for display.
 * short → "Jan 5, 2026" (list tables); long → "January 5, 2026" (detail headers).
 */
export function formatDate(
  iso: string | null | undefined,
  style: DateStyle = 'short',
): string {
  if (!iso) return '—'
  // A bare YYYY-MM-DD is a calendar day, not UTC midnight (which would shift a
  // day earlier in negative UTC offsets and disagree with the PDF).
  const bare = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  const d = bare ? new Date(Number(bare[1]), Number(bare[2]) - 1, Number(bare[3])) : new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString(undefined, {
    month: style === 'long' ? 'long' : 'short',
    day: 'numeric',
    year: 'numeric',
  })
}
