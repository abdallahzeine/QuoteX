/** Average glyph width as a share of the font size; digits in Plex are 0.6. */
const GLYPH = 0.58

type Room = { width: number; fontSize: number; padding: number }

/** Columns that must not wrap: as wide as their longest value. */
const TIGHT = new Set(['index', 'quantity', 'unit_price', 'total_price'])

/** A short label stays on its line ("Model no."); a long one may wrap between words. */
const headerChars = (label: string) =>
  Math.max(
    0,
    ...label.split('\n').flatMap((line) =>
      line.length <= 12 ? [line.length] : line.split(/\s+/).map((word) => word.length),
    ),
  )

/**
 * CSS widths for the visible columns. Numbers get the room they need, the item
 * name gets what is left.
 */
export function columnWidths(
  ids: string[],
  headers: string[],
  rows: string[][],
  { width, fontSize, padding }: Room,
): string[] {
  const chars = (count: number) => count * fontSize * GLYPH + padding * 2 + 2
  const natural = ids.map((id, column) => {
    let values = 0
    for (const row of rows) {
      const length = row[column].length
      if (length > values) values = length
    }
    const header = chars(headerChars(headers[column]))
    if (TIGHT.has(id)) return Math.max(header, chars(values))
    if (id === 'model_number' || id === 'manufacturer') {
      return Math.max(header, Math.min(chars(values), width * 0.2))
    }
    return Math.max(header, width * 0.14)
  })

  const nameAt = ids.indexOf('name')
  if (nameAt >= 0) {
    const others = natural.reduce((sum, value, i) => (i === nameAt ? sum : sum + value), 0)
    // The name never drops below a quarter of the table.
    const squeeze = Math.min(1, (width * 0.75) / (others || 1))
    for (let i = 0; i < natural.length; i += 1) natural[i] *= squeeze
    natural[nameAt] = width - others * squeeze
  }

  const total = natural.reduce((sum, value) => sum + value, 0)
  return natural.map((value) => `${((value / total) * 100).toFixed(2)}%`)
}
