// Helpers for the engine's tests. Node only.
import { getDocument, OPS } from 'pdfjs-dist/legacy/build/pdf.mjs'
import { initSync } from 'takumi-pdf/no-init'
import type { DocumentType, TemplateConfig, TemplateStyle } from '../../api/printTemplates'
import { renderDocument, type RenderResources } from './render/renderDocument'
import { sampleModelFor } from './samples'
import type { PdfDocumentModel, PdfRenderInput } from './types'

// Imported through a variable so the app's type check needs no Node types.
const fsModule = 'node:fs'
const { readFileSync } = (await import(/* @vite-ignore */ fsModule)) as {
  readFileSync(path: string): Uint8Array<ArrayBuffer>
}

export const readModule = (path: string) => new Uint8Array(readFileSync(`node_modules/${path}`))
export const readText = (path: string) => new TextDecoder().decode(readModule(path))

initSync({ module: readModule('takumi-pdf/pkg/takumi_pdf_wasm_bg.wasm') })

const loadFont = async (file: string) => readModule(file)

/** A 4x2 opaque PNG: a logo twice as wide as tall. */
export const LOGO_PNG = Uint8Array.from(
  atob('iVBORw0KGgoAAAANSUhEUgAAAAQAAAACCAIAAADwyuo0AAAACXBIWXMAAA7EAAAOxAGVKw4bAAAAEElEQVR4nGMQCeiBIwZkDgBd2geB8BAqzwAAAABJRU5ErkJggg=='),
  (char) => char.charCodeAt(0),
)

const ALL_FIELDS = {
  'company.name': null,
  'company.email': null,
  'company.phone': null,
  'company.website': null,
  'company.logo': null,
  'company.address': null,
  'company.tax_code': 'Tax registration',
  'company.commercial_registration': 'Commercial registration',
  'customer.name': 'Customer',
  'customer.phone': 'Phone',
  'doc.title': null,
  'doc.number': null,
  'doc.date': 'Issue date',
  'doc.due_date': 'Due date',
  'doc.reference': 'Reference',
  'doc.page_number': null,
  'totals.subtotal': 'Subtotal',
  'totals.tax': 'Tax',
  'totals.total': 'Total',
  'payment.method': 'Payment method',
  'payment.reference': 'Payment reference',
  'payment.paid_date': 'Paid on',
} as const

const HEADINGS: Record<DocumentType, [string, string, string]> = {
  quote: ['Quotation', 'Quote no.', 'Prepared for'],
  sales_order: ['Sales Order', 'Order no.', 'Sold to'],
  delivery_note: ['Delivery Note', 'Delivery no.', 'Deliver to'],
  invoice: ['Invoice', 'Invoice no.', 'Bill to'],
}

const STYLE: TemplateStyle = {
  theme: 'modern',
  accent_color: null,
  font: 'theme',
  page_size: 'a4',
  density: 'comfortable',
  table_style: 'line',
  header_layout: 'logo-left',
  logo_size: 'medium',
  running_header: true,
}

/** The built-in template, as backend/print_presets/defaults.py defines it. */
export function factoryConfig(type: DocumentType): TemplateConfig {
  const [title, numberLabel, customerLabel] = HEADINGS[type]
  const delivery = type === 'delivery_note'
  const invoice = type === 'invoice'
  const quote = type === 'quote'
  const hidden = new Set([
    ...(type === 'quote' ? ['doc.reference'] : []),
    ...(quote || invoice ? [] : ['doc.due_date']),
  ])
  const fields = Object.fromEntries(
    Object.entries(ALL_FIELDS).map(([id, label]) => [
      id,
      { visible: !hidden.has(id), label: id === 'doc.due_date' && quote ? 'Valid until' : label },
    ]),
  ) as TemplateConfig['fields']
  const sections = (
    ['header', 'customer', 'items', 'totals', 'payment_status', 'terms', 'signature', 'footer'] as const
  ).map((id) => ({
    id,
    visible:
      id === 'totals' ? !delivery
      : id === 'payment_status' ? invoice
      : id === 'terms' ? !delivery
      : id === 'signature' ? delivery
      : true,
    ...(id === 'customer' ? { label: customerLabel } : {}),
  }))
  const columns = [
    ['index', '#'],
    ['name', 'Item'],
    ['model_number', 'Model no.'],
    ['manufacturer', 'Manufacturer'],
    ['quantity', 'Qty'],
    ['unit_price', 'Unit price'],
    ['total_price', 'Total'],
  ].map(([id, label]) => ({
    id,
    label,
    visible: id !== 'manufacturer' && !(delivery && (id === 'unit_price' || id === 'total_price')),
  }))
  return {
    version: 2,
    document_type: type,
    title,
    number_label: numberLabel,
    sections,
    fields,
    item_columns: columns,
    custom_blocks: [],
    style: { ...STYLE },
    currency: '',
    due_days: quote ? 14 : invoice ? 30 : null,
    terms_text: quote
      ? 'This quote is valid for {days} days from the issue date.'
      : invoice
        ? 'Payment is due within {days} days of the invoice date.'
        : '',
    footer_text: '',
    watermark: '',
    signature_labels: ['Received by', 'Signature', 'Date'],
  }
}

/** The factory template and sample model of a type, changed by `edit`. */
export function sampleInput(
  type: DocumentType = 'invoice',
  edit?: (config: TemplateConfig, model: PdfDocumentModel) => void,
): PdfRenderInput {
  const input = { config: factoryConfig(type), model: sampleModelFor(type) }
  edit?.(input.config, input.model)
  return input
}

export const manyItems = (count: number): PdfDocumentModel['items'] =>
  Array.from({ length: count }, (_, i) => ({
    id: i + 1,
    name: `Part number ${String(i + 1).padStart(3, '0')}`,
    modelNumber: `M-${i + 1}`,
    manufacturer: 'Maker',
    quantity: 1,
    unitPrice: '10.00',
    totalPrice: '10.00',
  }))

const NOW = new Date('2026-03-14T09:00:00Z')

export const render = (input: PdfRenderInput, resources?: Partial<RenderResources>) =>
  renderDocument(input, { loadFont, now: NOW, ...resources })

export type ReadPage = {
  width: number
  height: number
  /** All text of the page in one line, spaces collapsed. */
  text: string
  items: { text: string; x: number; y: number; size: number; font: string }[]
  /** Fill colours and image sizes, in points, in drawing order. */
  fills: string[]
  images: { width: number; height: number }[]
}

async function readPdf(bytes: Uint8Array) {
  // pdfjs takes over the buffer it is given.
  const task = getDocument({ data: bytes.slice(), verbosity: 0 })
  const document = await task.promise
  const pages: ReadPage[] = []
  for (let number = 1; number <= document.numPages; number += 1) {
    const page = await document.getPage(number)
    const [, , width, height] = page.view
    const operators = await page.getOperatorList()
    const content = await page.getTextContent()
    const fills: string[] = []
    const images: ReadPage['images'] = []
    let matrix = [1, 0, 0, 1, 0, 0]
    const saved: number[][] = []
    operators.fnArray.forEach((fn, i) => {
      const args = operators.argsArray[i]
      if (fn === OPS.setFillRGBColor) fills.push(String(args[0]).toLowerCase())
      if (fn === OPS.save) saved.push(matrix)
      if (fn === OPS.restore) matrix = saved.pop() ?? matrix
      if (fn === OPS.transform) {
        const [a, b, c, d] = args as number[]
        const [m0, m1, m2, m3] = matrix
        matrix = [m0 * a + m2 * b, m1 * a + m3 * b, m0 * c + m2 * d, m1 * c + m3 * d, 0, 0]
      }
      if (fn === OPS.paintImageXObject) {
        images.push({
          width: Math.hypot(matrix[0], matrix[1]),
          height: Math.hypot(matrix[2], matrix[3]),
        })
      }
    })
    const items = content.items.flatMap((item) => {
      if (!('str' in item) || !item.str.trim()) return []
      const font = page.commonObjs.has(item.fontName)
        ? (page.commonObjs.get(item.fontName) as { name: string }).name
        : ''
      return [
        {
          text: item.str,
          x: item.transform[4] as number,
          y: height - (item.transform[5] as number),
          size: Math.hypot(item.transform[0], item.transform[1]),
          font,
        },
      ]
    })
    const text = content.items
      .map((item) => ('str' in item ? item.str + (item.hasEOL ? ' ' : '') : ''))
      .join('')
      .replace(/\s+/g, ' ')
    pages.push({ width, height, text, items, fills, images })
  }
  const metadata = await document.getMetadata()
  await task.destroy()
  return {
    pages,
    text: pages.map((page) => page.text).join(' '),
    info: metadata.info as Record<string, string>,
  }
}

export const renderAndRead = async (input: PdfRenderInput, resources?: Partial<RenderResources>) =>
  readPdf(await render(input, resources))
