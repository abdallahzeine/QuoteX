// The bundled fonts have no glyphs for Arabic presentation forms or full-width
// forms, which text pasted from older systems often holds. NFKC maps them to
// ordinary characters. Other text is left exactly as typed.
const COMPATIBILITY_FORMS = /[\uFB50-\uFDFF\uFE70-\uFEFF\uFF00-\uFFEF]+/g

const normalizeText = (text: string) =>
  text.replace(COMPATIBILITY_FORMS, (run) => run.normalize('NFKC'))

/** `normalizeText` on every string of a plain data value. */
export function normalizeStrings<T>(value: T): T {
  if (typeof value === 'string') return normalizeText(value) as T
  if (Array.isArray(value)) return value.map(normalizeStrings) as T
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, entry]) => [key, normalizeStrings(entry)]),
    ) as T
  }
  return value
}
