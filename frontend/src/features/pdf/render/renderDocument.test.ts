// @vitest-environment node
import { describe, expect, it } from 'vitest'
import type {
  DocumentType,
  TemplateBlockPlacement,
  TemplateConfig,
  TemplateStyle,
} from '../../../api/printTemplates'
import { LOGO_PNG, manyItems, render, renderAndRead, sampleInput, type ReadPage } from '../testing'
import type { PdfDocumentModel } from '../types'

type Edit = (config: TemplateConfig, model: PdfDocumentModel) => void

const read = (type: DocumentType, edit?: Edit, logo?: Uint8Array) =>
  renderAndRead(sampleInput(type, edit), { logo })

const section = (config: TemplateConfig, id: string) => config.sections.find((s) => s.id === id)!
const column = (config: TemplateConfig, id: string) => config.item_columns.find((c) => c.id === id)!

const count = (text: string, part: string) => text.split(part).length - 1
const find = (page: ReadPage, text: string) => page.items.find((item) => item.text === text)!

/** An invoice with every optional thing filled in, so each option has something to change. */
const full: Edit = (config, model) => {
  config.fields['doc.reference'].visible = true
  section(config, 'signature').visible = true
  config.footer_text = 'Footer words'
  model.payment = { status: 'paid', method: 'Cash', reference: 'RCPT-77', paidAt: '2026-03-20' }
  model.receivedBy = 'Receiver Person'
}

describe('the four document types', () => {
  it.each([
    ['quote', ['Quotation', 'Quote no.', '1042', 'Valid until', '28 Mar 2026', 'PREPARED FOR']],
    ['sales_order', ['Sales Order', 'SO-2026-0042', 'Quote 1042', 'SOLD TO']],
    ['delivery_note', ['Delivery Note', 'DN-2026-0042', 'DELIVER TO', 'Received by', 'Signature']],
    ['invoice', ['Invoice', 'INV-2026-0042', 'Due date', '13 Apr 2026', 'BILL TO', 'UNPAID']],
  ] as const)('renders a one-page %s', async (type, expected) => {
    const pdf = await read(type)
    expect(pdf.pages).toHaveLength(1)
    for (const text of [...expected, 'Northstar Trading Co.', 'Acme Industrial Services Ltd.', 'Page 1 of 1']) {
      expect(pdf.text).toContain(text)
    }
  })

  it('writes the title, author, language and creation date', async () => {
    const { info } = await read('invoice')
    expect(info.Title).toBe('Invoice INV-2026-0042')
    expect(info.Author).toBe('Northstar Trading Co.')
    expect(info.Language).toBe('en')
    expect(info.CreationDate).toBe('D:20260314090000Z')
  })

  it('keeps prices and totals off a delivery note', async () => {
    const pdf = await read('delivery_note')
    expect(pdf.text).not.toMatch(/Unit price|Subtotal|2,220\.00/)
  })

  it('formats money with separators, and the tax with its rate', async () => {
    const pdf = await read('invoice')
    for (const text of ['11,064.00', 'Tax (VAT 15%)', '1,659.60', '12,723.60']) {
      expect(pdf.text).toContain(text)
    }
  })
})

describe('long documents', () => {
  const long: Edit = (config, model) => {
    model.items = manyItems(78)
    config.footer_text = 'Footer words'
  }

  it('repeats the table header and footer, and ends with the totals', async () => {
    const { pages, text } = await read('invoice', long)
    expect(pages.length).toBeGreaterThan(2)
    pages.forEach((page, index) => {
      if (page.text.includes('Part number')) {
        expect(page.text).toContain('Model no.')
        expect(page.text).toContain('Unit price')
      }
      expect(page.text).toContain(`Page ${index + 1} of ${pages.length}`)
      expect(page.text).toContain('Footer words')
      expect(page.text.includes('Subtotal')).toBe(index === pages.length - 1)
    })
    for (let n = 1; n <= 78; n += 1) {
      expect(count(text, `Part number ${String(n).padStart(3, '0')}`)).toBe(1)
    }
  })

  it('adds the running header from the second page', async () => {
    const { pages } = await read('invoice', long)
    // Page 1 has the number in its header block; later pages in the running header.
    expect(count(pages[0].text, 'INV-2026-0042')).toBe(1)
    expect(count(pages[0].text, 'Northstar Trading Co.')).toBe(1)
    for (const page of pages.slice(1)) {
      expect(page.text).toContain('Northstar Trading Co.')
      expect(page.text).toContain('INV-2026-0042')
    }
  })

  it('leaves the running header out when it is switched off', async () => {
    const { pages } = await read('invoice', (config, model) => {
      long(config, model)
      config.style.running_header = false
    })
    for (const page of pages.slice(1)) expect(page.text).not.toContain('Northstar Trading Co.')
  })

  it('never splits a row across pages', async () => {
    const { pages } = await read('quote', (_config, model) => {
      model.items = manyItems(40).map((item, i) => ({
        ...item,
        name: `start${i} ${'wrapping words '.repeat(20)}end${i}.`,
      }))
    })
    for (let i = 0; i < 40; i += 1) {
      const starts = pages.findIndex((page) => new RegExp(`start${i}\\b`).test(page.text))
      expect(pages[starts].text).toMatch(new RegExp(`end${i}\\.`))
    }
  })
})

describe('characters', () => {
  it('draws Arabic values with an Arabic font', async () => {
    const { pages, text } = await read('invoice', (_config, model) => {
      model.customer.name = 'المنازل'
    })
    expect(text).toContain('المنازل')
    expect(pages[0].items.some((item) => item.font.includes('IBMPlexSansArabic'))).toBe(true)
  })

  it.each(['sans', 'serif'] as const)('draws symbols and Greek in the %s font', async (font) => {
    const symbols = '™ ° ± × Ω · – “q” ‘x’ Ελλάδα'
    const { text } = await read('quote', (config, model) => {
      config.style.font = font
      model.items[0].name = symbols
    })
    expect(text.normalize('NFC')).toContain(symbols)
  })

  it('normalizes presentation and full-width forms, and only those', async () => {
    const { text, info } = await read('quote', (_config, model) => {
      model.company.name = 'ＡＢＣ １２３'
      model.items[0].name = 'mm² ﬁx'
    })
    expect(info.Author).toBe('ABC 123')
    expect(text).toContain('ABC 123')
    expect(text).toContain('mm²')
  })

  it('does not fail on a character no font has', async () => {
    const pdf = await read('quote', (_config, model) => {
      model.items[0].name = 'emoji 😀 and 漢字'
    })
    expect(pdf.text).toContain('emoji')
  })
})

describe('every style option changes the document', () => {
  const changes: Partial<TemplateStyle>[] = [
    ...(['blueprint', 'corporate', 'elegant', 'executive', 'forest', 'minimal', 'professional', 'vivid'] as const).map(
      (theme) => ({ theme }),
    ),
    { accent_color: '#c0392b' },
    { font: 'serif' },
    { page_size: 'letter' },
    { density: 'compact' },
    { density: 'spacious' },
    ...(['grid', 'minimal', 'striped', 'bordered', 'primary-header'] as const).map((table_style) => ({
      table_style,
    })),
    { header_layout: 'logo-right' },
    { header_layout: 'centered' },
    { logo_size: 'small' },
    { logo_size: 'large' },
  ]
  const bytes = (patch: Partial<TemplateStyle>) =>
    render(
      sampleInput('invoice', (config) => Object.assign(config.style, patch)),
      { logo: LOGO_PNG },
    )

  it('renders the same input to the same bytes', async () => {
    expect(await bytes({})).toEqual(await bytes({}))
  })

  it('gives each value its own output', async () => {
    const outputs = [await bytes({})]
    for (const patch of changes) outputs.push(await bytes(patch))
    expect(new Set(outputs.map((output) => output.join())).size).toBe(changes.length + 1)
  })

  it('sets the page size', async () => {
    const a4 = await read('quote')
    const letter = await read('quote', (config) => (config.style.page_size = 'letter'))
    expect([Math.round(a4.pages[0].width), Math.round(a4.pages[0].height)]).toEqual([595, 842])
    expect([letter.pages[0].width, letter.pages[0].height]).toEqual([612, 792])
  })

  it('uses the accent for fills and picks readable text on it', async () => {
    const dark = await read('invoice', (config) => {
      config.style.accent_color = '#112233'
      config.style.table_style = 'primary-header'
    })
    expect(dark.pages[0].fills).toContain('#112233')
    expect(dark.pages[0].fills).toContain('#ffffff')
  })

  it('switches to the serif files', async () => {
    const serif = await read('quote', (config) => (config.style.font = 'serif'))
    const fonts = serif.pages[0].items.map((item) => item.font)
    expect(fonts.some((font) => font.includes('IBMPlexSerif'))).toBe(true)
    expect(fonts.some((font) => font.includes('NotoNaskhArabic'))).toBe(true)
    expect(fonts.filter((font) => font.includes('IBMPlexSans'))).toEqual([])
  })

  it('places the header by its layout', async () => {
    const at = async (header_layout: TemplateStyle['header_layout']) => {
      const page = (await read('quote', (config) => (config.style.header_layout = header_layout))).pages[0]
      return { title: find(page, 'Quotation').x, seller: find(page, 'Northstar').x, width: page.width }
    }
    const left = await at('logo-left')
    const right = await at('logo-right')
    const centered = await at('centered')
    expect(left.seller).toBeLessThan(left.title)
    expect(right.title).toBeLessThan(right.seller)
    expect(Math.abs(centered.title - centered.width / 2)).toBeLessThan(60)
  })

  it('sizes the logo, keeping its shape', async () => {
    const size = async (logo_size: TemplateStyle['logo_size']) =>
      (await read('quote', (config) => (config.style.logo_size = logo_size), LOGO_PNG)).pages[0].images[0]
    const [small, medium, large] = [await size('small'), await size('medium'), await size('large')]
    expect(small.height).toBeLessThan(medium.height)
    expect(medium.height).toBeLessThan(large.height)
    expect(large.width / large.height).toBeCloseTo(2, 1)
  })
})

describe('every text option is printed', () => {
  it.each<[string, Edit, string]>([
    ['title', (c) => (c.title = 'Custom Title'), 'Custom Title'],
    ['number_label', (c) => (c.number_label = 'Ref code'), 'Ref code'],
    ['currency', (c) => (c.currency = 'SAR'), 'SAR 12,723.60'],
    ['due_days', (c) => (c.due_days = 3), '17 Mar 2026'],
    ['due_days in the terms', (c) => (c.due_days = 3), 'within 3 days'],
    ['terms_text', (c) => (c.terms_text = 'Own terms line'), 'Own terms line'],
    ['footer_text', (c) => (c.footer_text = 'Thanks a lot'), 'Thanks a lot'],
    ['watermark', (c) => (c.watermark = 'Void'), 'VOID'],
    ['signature_labels', (c) => (c.signature_labels = ['Stamp']), 'Stamp'],
    ...(['header', 'items', 'totals', 'signature', 'footer'] as const).map(
      (id): [string, Edit, string] => [
        `${id} section label`,
        (c) => (section(c, id).label = 'Section words'),
        id === 'footer' ? 'Section words' : 'SECTION WORDS',
      ],
    ),
    ...(['customer', 'payment_status', 'terms'] as const).map((id): [string, Edit, string] => [
      `${id} section label`,
      (c) => (section(c, id).label = 'Section words'),
      'SECTION WORDS',
    ]),
  ])('%s', async (_name, edit, expected) => {
    const pdf = await read('invoice', (config, model) => {
      full(config, model)
      edit(config, model)
    })
    expect(pdf.text).toContain(expected)
  })

  const values: Record<string, string> = {
    'company.name': 'Northstar Trading Co.',
    'company.email': 'sales@northstar.example',
    'company.phone': '+966 12 555 0142',
    'company.website': 'www.northstar.example',
    'company.address': '100 Example Street',
    'company.tax_code': '300000000000003',
    'company.commercial_registration': '1000000000',
    'customer.name': 'Acme Industrial Services Ltd.',
    'customer.phone': '+966 55 019 8842',
    'doc.title': 'Invoice Invoice no.',
    'doc.number': 'INV-2026-0042',
    'doc.date': '14 Mar 2026',
    'doc.due_date': '13 Apr 2026',
    'doc.reference': 'DN-2026-0042',
    'doc.page_number': 'Page 1 of',
    'totals.subtotal': '11,064.00',
    'totals.tax': '1,659.60',
    'totals.total': '12,723.60',
    'payment.method': 'Cash',
    'payment.reference': 'RCPT-77',
    'payment.paid_date': '20 Mar 2026',
  }

  it.each(Object.entries(values))('hides and labels %s', async (id, value) => {
    const fieldId = id as keyof TemplateConfig['fields']
    // The running header would repeat the company and number on page 2.
    const base: Edit = (config, model) => {
      full(config, model)
      config.style.running_header = false
    }
    const shown = await read('invoice', (config, model) => {
      base(config, model)
      config.fields[fieldId].label = 'Mylabel'
    })
    expect(shown.text).toContain('Mylabel')

    const hidden = await read('invoice', (config, model) => {
      base(config, model)
      config.fields[fieldId].visible = false
    })
    expect(hidden.text).not.toContain(value)
  })

  it('shows and hides the logo, and captions it with its label', async () => {
    const shown = await read('quote', (c) => (c.fields['company.logo'].label = 'Caption'), LOGO_PNG)
    const hidden = await read('quote', (c) => (c.fields['company.logo'].visible = false), LOGO_PNG)
    expect(shown.pages[0].images).toHaveLength(1)
    expect(shown.text).toContain('Caption')
    expect(hidden.pages[0].images).toHaveLength(0)
  })
})

describe('sections', () => {
  const ids = ['header', 'customer', 'items', 'totals', 'payment_status', 'terms', 'signature', 'footer'] as const
  const markers = ['Northstar Trading Co.', 'BILL TO', 'Model no.', 'Subtotal', 'PAYMENT STATUS', 'TERMS AND', 'Received by', 'Page 1']

  it('renders every combination, printing exactly the visible ones', async () => {
    for (let mask = 0; mask < 2 ** ids.length; mask += 1) {
      const { text } = await read('invoice', (config) => {
        config.style.running_header = false
        ids.forEach((id, i) => (section(config, id).visible = Boolean(mask & (1 << i))))
      })
      markers.forEach((marker, i) => {
        expect(text.includes(marker), `${ids[i]} with mask ${mask}`).toBe(Boolean(mask & (1 << i)))
      })
    }
  }, 120_000)

  it('follows the section order, with the footer always last on the page', async () => {
    const { pages } = await read('invoice', (config, model) => {
      config.sections.reverse()
      model.items = model.items.slice(0, 2)
    })
    expect(pages).toHaveLength(1)
    const y = (text: string) => find(pages[0], text).y
    expect(y('TERMS')).toBeLessThan(y('Subtotal'))
    expect(y('Subtotal')).toBeLessThan(y('BILL'))
    expect(y('BILL')).toBeLessThan(y('Northstar'))
    expect(y('Northstar')).toBeLessThan(y('Page 1 of 1'))
  })

  const placements: TemplateBlockPlacement[] = [
    'header_after',
    'customer_after',
    'items_after',
    'totals_after',
    'terms_before',
    'terms_after',
  ]

  it('places text blocks by placement and order, under hidden sections too', async () => {
    const { pages } = await read('invoice', (config) => {
      section(config, 'totals').visible = false
      config.custom_blocks = placements.flatMap((placement, i) => [
        { id: `b${i}`, placement, title: '', content: `second-${placement}`, order: 2 },
        { id: `a${i}`, placement, title: '', content: `first-${placement}`, order: 1 },
      ])
    })
    const items = pages.flatMap((page, n) => page.items.map((item) => ({ ...item, y: item.y + n * 1000 })))
    const y = (text: string) => items.find((item) => item.text === text)!.y
    const order = [
      'Northstar',
      'first-header_after',
      'second-header_after',
      'BILL',
      'first-customer_after',
      'second-customer_after',
      'Model',
      'first-items_after',
      'second-items_after',
      'first-totals_after',
      'second-totals_after',
      'first-terms_before',
      'second-terms_before',
      'TERMS',
      'first-terms_after',
      'second-terms_after',
    ]
    expect([...order].sort((a, b) => y(a) - y(b))).toEqual(order)
  })

  it('leaves out a terms line that needs a number of days when there is none', async () => {
    const { text } = await read('quote', (config, model) => {
      config.due_days = null
      config.terms_text = 'Valid {days} days.\nAlways printed.'
      model.companyTerms = 'Company line.'
    })
    expect(text).not.toContain('Valid')
    expect(text).not.toContain('{days}')
    expect(text.indexOf('Company line.')).toBeLessThan(text.indexOf('Always printed.'))
  })

  it('prints a known receiver on the first signature line', async () => {
    const { text } = await read('delivery_note', (_c, model) => (model.receivedBy = 'Receiver Person'))
    expect(text).toContain('Receiver Person')
  })
})

describe('columns', () => {
  it('follows order, labels and visibility, and draws custom blank columns', async () => {
    const { pages, text } = await read('quote', (config) => {
      column(config, 'manufacturer').visible = true
      column(config, 'model_number').visible = false
      column(config, 'name').label = 'Product'
      config.item_columns.reverse()
      config.item_columns.push({ id: 'custom_1', visible: true, label: 'Checked by' })
    })
    expect(text).toContain('Sensata')
    expect(text).not.toContain('TH-220')
    expect(find(pages[0], 'Total').x).toBeLessThan(find(pages[0], 'Product').x)
    expect(text).toContain('Checked by')
  })

  it('copes with every column hidden', async () => {
    const { text } = await read('quote', (config) => config.item_columns.forEach((c) => (c.visible = false)))
    expect(text).not.toContain('TH-220')
    expect(text).toContain('12,723.60')
  })

  it('says so when there are no items', async () => {
    const { text } = await read('quote', (_config, model) => (model.items = []))
    expect(text).toContain('No items')
  })

  it('prints totals while the items are hidden', async () => {
    const { text } = await read('quote', (config) => (section(config, 'items').visible = false))
    expect(text).toContain('12,723.60')
    expect(text).not.toContain('TH-220')
  })
})

describe('missing data', () => {
  it('renders without any company, customer, date or reference', async () => {
    const { text } = await read('delivery_note', (_config, model) => {
      model.company = {
        name: '', email: '', phone: '', website: '', address: '',
        taxCode: '', commercialRegistration: '', logoUrl: null,
      }
      model.customer = { name: '', phone: '' }
      model.date = null
      model.references = []
    })
    expect(text).toContain('DN-2026-0042')
    expect(text).not.toMatch(/Issue date|Reference|DELIVER TO|undefined|null|NaN/)
  })

  it.each([
    ['not an image', new TextEncoder().encode('<html>404</html>')],
    ['a truncated PNG', LOGO_PNG.slice(0, 40)],
    ['nothing', new Uint8Array()],
  ])('renders when the logo is %s', async (_name, logo) => {
    const pdf = await read('quote', undefined, logo)
    expect(pdf.text).toContain('Quotation')
  })

  it('stops when the signal is already aborted', async () => {
    await expect(render(sampleInput(), { signal: AbortSignal.abort() })).rejects.toMatchObject({
      name: 'AbortError',
    })
  })
})

describe('page bands', () => {
  const crowded: Edit = (config, model) => {
    model.company.name = 'Very Long Company Name '.repeat(8)
    model.items = manyItems(60)
    config.title = 'A rather long document title that goes on and on'
    config.footer_text = 'Footer sentence number one. '.repeat(7)
    section(config, 'footer').label = 'Footerlabel'
    config.custom_blocks = [
      {
        id: 'long',
        placement: 'terms_after',
        title: 'Clauses',
        content: Array.from({ length: 150 }, (_, i) => `clause-${i + 1}.`).join('\n'),
      },
    ]
  }

  it('never overlaps the body, however long their text is', async () => {
    const { pages, text } = await read('invoice', crowded)
    const body = /^(Part|clause-\d+\.|CLAUSES|Model)$/
    pages.forEach((page, index) => {
      const ys = page.items.filter((item) => body.test(item.text)).map((item) => item.y)
      if (!ys.length) return
      expect(Math.max(...ys)).toBeLessThan(find(page, 'Footerlabel').y - 8)
      // The running header is the first line of every later page.
      if (index) expect(Math.min(...ys)).toBeGreaterThan(page.items[0].y + 8)
    })
    expect(text).toContain('CLAUSES')
    expect(text).toContain('clause-1.')
    expect(text).toContain('clause-150.')
  })

  it('does not move the body for a watermark', async () => {
    const plain = await read('quote')
    const marked = await read('quote', (config) => (config.watermark = 'Draft'))
    expect(find(marked.pages[0], 'Northstar').y).toBe(find(plain.pages[0], 'Northstar').y)
  })
})
