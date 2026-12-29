/** Average glyph width as a share of the font size. */
const GLYPH = 0.58
/** The same for a single word. */
const WORD = 0.62
/** Digits in Plex. Points and commas are half as wide. */
const DIGIT = 0.6

type Room = { width: number; fontSize: number; padding: number }

/** Columns that must not wrap: as wide as their longest value. */
const TIGHT = new Set(['index', 'quantity', 'unit_price', 'total_price'])

/** What the name gets of the room it shares with the description. */
const NAME_SHARE = 0.42

/** A short label stays on its line ("Model no."); a long one may wrap between words. */
const headerChars = (label: string) =>
  Math.max(
    0,
    ...label.split('\n').flatMap((line) =>
      line.length <= 12 ? [line.length] : line.split(/\s+/).map((word) => word.length),
    ),
  )

const wordChars = (text: string, breaks = /\s+/) =>
  Math.max(0, ...text.split(breaks).map((word) => word.length))

/**
 * CSS widths for the visible columns. Numbers get the room they need; the item
 * name and its description share what is left.
 */
export function columnWidths(
  ids: string[],
  headers: string[],
  rows: string[][],
  { width, fontSize, padding }: Room,
): string[] {
  const chars = (count: number, glyph = GLYPH) => count * fontSize * glyph + padding * 2 + 2
  const digits = (value: string) => value.length - (value.match(/[.,]/g)?.length ?? 0) / 2
  const longest = (column: number, length: (value: string) => number) =>
    rows.reduce((most, row) => Math.max(most, length(row[column])), 0)

  const name = ids.indexOf('name')
  // A description column of dashes only needs room for its header.
  const description = ids.findIndex(
    (id, column) => id === 'description' && rows.some((row) => row[column] !== '–'),
  )
  const shared = [name, description].filter((column) => column >= 0)

  // What each column would like, and what keeps its words whole.
  const columns = ids.map((id, column) => {
    const header = chars(headerChars(headers[column]))
    const values = chars(longest(column, (value) => value.length))
    // One word has no spaces to even it out, and the serif faces run wide.
    const wordWidth = (breaks?: RegExp) =>
      chars(longest(column, (value) => wordChars(value, breaks)), WORD)
    // Only a long model number wraps, after one of its hyphens.
    const word =
      id === 'model_number'
        ? Math.max(wordWidth(/\s+|(?<=-)/), Math.min(wordWidth(), width * 0.13))
        : wordWidth()
    if (TIGHT.has(id)) {
      const tight = Math.max(header, chars(longest(column, digits), DIGIT))
      return { want: tight, least: tight }
    }
    const want =
      id === 'model_number' || id === 'manufacturer' ? Math.min(values, width * 0.2)
      : id === 'description' ? 0
      : width * 0.14
    return {
      want: Math.max(header, want),
      least: Math.max(header, Math.min(word, width * 0.2)),
    }
  })
  const widths = columns.map((column) => column.want)

  if (shared.length) {
    const others = columns.filter((_, column) => !shared.includes(column))
    const least = others.reduce((sum, column) => sum + column.least, 0)
    const spare = others.reduce((sum, column) => sum + Math.max(0, column.want - column.least), 0)
    // The text columns never drop below this much of the table.
    const reserved = width * (shared.length > 1 ? 0.5 : 0.25)
    const give = Math.min(1, Math.max(0, (width - reserved - least) / (spare || 1)))
    let left = width
    columns.forEach((column, i) => {
      if (shared.includes(i)) return
      widths[i] = column.least + Math.max(0, column.want - column.least) * give
      left -= widths[i]
    })
    left = Math.max(left, width * 0.1)
    if (shared.length > 1) {
      widths[name] = Math.min(
        Math.max(left * NAME_SHARE, columns[name].least),
        Math.max(left - columns[description].least, left * NAME_SHARE),
      )
      widths[description] = left - widths[name]
    } else {
      widths[shared[0]] = left
    }
  }

  const total = widths.reduce((sum, value) => sum + value, 0)
  return widths.map((value) => `${((value / total) * 100).toFixed(2)}%`)
}
