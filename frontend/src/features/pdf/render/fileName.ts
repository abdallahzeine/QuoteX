import type { PdfRenderInput } from '../types'

// Characters Windows forbids, control characters, and the invisible marks that
// reorder text and would disguise a name.
// eslint-disable-next-line no-control-regex
const FORBIDDEN = /[<>:"/\\|?*\u0000-\u001f\u007f\u200e\u200f\u202a-\u202e\u2066-\u2069]/g

const MAX_PART = 60

const clean = (part: string) =>
  Array.from(part.replace(FORBIDDEN, ' ').replace(/\s+/g, ' ').trim())
    .slice(0, MAX_PART)
    .join('')
    .replace(/[. ]+$/, '')

/** `<Title>-<number>-<customer>.pdf`, safe on Windows. Arabic is kept. */
export function pdfFileName({ config, model }: PdfRenderInput): string {
  const name = [config.title, model.number, model.customer.name].map(clean).filter(Boolean).join('-')
  return `${name || 'document'}.pdf`
}
