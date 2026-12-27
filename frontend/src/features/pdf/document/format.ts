const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const DECIMAL = /^(-?)(\d*)(?:\.(\d*))?$/

function groupThousands(digits: string) {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

/**
 * "1234567.005" -> "1,234,567.01". Works on the digits of the decimal string,
 * so no value passes through a float. Anything that is not a plain decimal is
 * returned as it is.
 */
export function formatMoney(value: string): string {
  const match = DECIMAL.exec(value.trim())
  if (!match || !(match[2] || match[3])) return value
  const [, sign, whole, fraction = ''] = match
  const padded = fraction.padEnd(3, '0')
  let cents = BigInt((whole || '0') + padded.slice(0, 2))
  if (padded[2] >= '5') cents += 1n
  const digits = cents.toString().padStart(3, '0')
  const minus = sign && cents !== 0n ? '-' : ''
  return `${minus}${groupThousands(digits.slice(0, -2))}.${digits.slice(-2)}`
}

export function formatQuantity(value: number): string {
  const [whole, fraction] = String(value).split('.')
  return fraction ? `${groupThousands(whole)}.${fraction}` : groupThousands(whole)
}

/** A calendar day in local time. A bare `YYYY-MM-DD` is that day everywhere. */
function toDay(iso: string): Date | null {
  const bare = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  const date = bare ? new Date(Number(bare[1]), Number(bare[2]) - 1, Number(bare[3])) : new Date(iso)
  return Number.isNaN(date.getTime()) ? null : date
}

const showDay = (date: Date) => `${date.getDate()} ${MONTHS[date.getMonth()]} ${date.getFullYear()}`

export function formatDate(iso: string | null): string {
  if (!iso) return ''
  const date = toDay(iso)
  return date ? showDay(date) : iso
}

export function formatDateAfter(iso: string | null, days: number): string {
  const date = iso ? toDay(iso) : null
  if (!date) return ''
  date.setDate(date.getDate() + days)
  return showDay(date)
}
