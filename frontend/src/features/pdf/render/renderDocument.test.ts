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

/** A quote with every optional thing filled in, so each option has something to change. */
const full: Edit = (config) => {
  section(config, 'signature').visible = true
  config.footer_text = 'Footer words'
}

describe('the two document types', () => {
  it.each([
    ['quote', ['Quotation', 'Quote no.', '1042', 'Valid until', '28 Mar 2026', 'PREPARED FOR']],
    ['delivery_note', ['Delivery Note', 'DN-2026-0042', 'Quote 1042', 'DELIVER TO', 'Received by', 'Signature']],
  ] as const)('renders a one-page %s', async (type, expected) => {
    const pdf = await read(type)
    expect(pdf.pages).toHaveLength(1)
    for (const text of [...expected, 'Northstar Trading Co.', 'Acme Industrial Services Ltd.', 'Page 1 of 1']) {
      expect(pdf.text).toContain(text)
    }
  })

  it('writes the title, author, language and creation date', async () => {
    const { info } = await read('quote')
    expect(info.Title).toBe('Quotation 1042')
    expect(info.Author).toBe('Northstar Trading Co.')
    expect(info.Language).toBe('en')
    expect(info.CreationDate).toBe('D:20260314090000Z')
  })

  it('keeps prices and totals off a delivery note', async () => {
    const pdf = await read('delivery_note')
    expect(pdf.text).not.toMatch(/Unit price|Subtotal|2,220\.00/)
  })

  it('formats money with separators, and the tax with its rate', async () => {
    const pdf = await read('quote')
    for (const text of ['11,064.00', 'Discount (5%)', '-553.20', 'Tax (VAT 15%)', '1,576.62', '12,087.42']) {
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
    const { pages, text } = await read('quote', long)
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
    const { pages } = await read('quote', long)
    // Page 1 has the number in its header block; later pages in the running header.
    expect(count(pages[0].text, '1042')).toBe(1)
    expect(count(pages[0].text, 'Northstar Trading Co.')).toBe(1)
    for (const page of pages.slice(1)) {
      expect(page.text).toContain('Northstar Trading Co.')
      expect(page.text).toContain('1042')
    }
  })

  it('leaves the running header out when it is switched off', async () => {
    const { pages } = await read('quote', (config, model) => {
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
    const { pages, text } = await read('quote', (_config, model) => {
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
      sampleInput('quote', (config) => Object.assign(config.style, patch)),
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
    const dark = await read('quote', (config) => {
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
    ['currency', (c) => (c.currency = 'SAR'), 'SAR 12,087.42'],
    ['due_days', (c) => (c.due_days = 3), '17 Mar 2026'],
    ['due_days in the terms', (c) => (c.due_days = 3), 'for 3 days'],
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
    ...(['customer', 'terms'] as const).map((id): [string, Edit, string] => [
      `${id} section label`,
      (c) => (section(c, id).label = 'Section words'),
      'SECTION WORDS',
    ]),
  ])('%s', async (_name, edit, expected) => {
    const pdf = await read('quote', (config, model) => {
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
    'doc.title': 'Quotation Quote no.',
    'doc.number': '1042',
    'doc.date': '14 Mar 2026',
    'doc.due_date': '28 Mar 2026',
    'doc.page_number': 'Page 1 of',
    'totals.subtotal': '11,064.00',
    'totals.discount': '553.20',
    'totals.tax': '1,576.62',
    'totals.total': '12,087.42',
  }

  it.each(Object.entries(values))('hides and labels %s', async (id, value) => {
    const fieldId = id as keyof TemplateConfig['fields']
    // The running header would repeat the company and number on page 2.
    const base: Edit = (config, model) => {
      full(config, model)
      config.style.running_header = false
    }
    const shown = await read('quote', (config, model) => {
      base(config, model)
      config.fields[fieldId].label = 'Mylabel'
    })
    expect(shown.text).toContain('Mylabel')

    const hidden = await read('quote', (config, model) => {
      base(config, model)
      config.fields[fieldId].visible = false
    })
    expect(hidden.text).not.toContain(value)
  })

  it('keeps the printed totals adding up with and without the discount line', async () => {
    const totals = async (change: (config: TemplateConfig, model: PdfDocumentModel) => void) =>
      (await read('quote', change)).text.match(/Subtotal .*/)![0]

    expect(await totals((c) => (c.currency = 'SAR'))).toMatch(
      /^Subtotal SAR 11,064.00 Discount \(5%\) -SAR 553.20 Tax \(VAT 15%\) SAR 1,576.62 Total SAR 12,087.42/,
    )
    // Switched off, the subtotal is the discounted one: 10,510.80 + 1,576.62.
    expect(await totals((c) => (c.fields['totals.discount'].visible = false))).toMatch(
      /^Subtotal 10,510.80 Tax \(VAT 15%\) 1,576.62 Total 12,087.42/,
    )
    // A fixed amount has no percentage, and no discount means no line.
    expect(await totals((_c, m) => (m.totals!.discount!.detail = null))).toMatch(/Discount -553.20/)
    expect(await totals((_c, m) => (m.totals!.discount = null))).not.toContain('Discount')
  })

  it('hides and labels the reference on a delivery note', async () => {
    const reference = async (change: Partial<TemplateConfig['fields']['doc.reference']>) =>
      (await read('delivery_note', (c) => Object.assign(c.fields['doc.reference'], change))).text
    expect(await reference({ label: 'Mylabel' })).toContain('Mylabel Quote 1042')
    expect(await reference({ visible: false })).not.toContain('Quote 1042')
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
  const ids = ['header', 'customer', 'items', 'totals', 'terms', 'signature', 'footer'] as const
  const markers = ['Northstar Trading Co.', 'PREPARED FOR', 'Model no.', 'Subtotal', 'TERMS AND', 'Received by', 'Page 1']

  it('renders every combination, printing exactly the visible ones', async () => {
    for (let mask = 0; mask < 2 ** ids.length; mask += 1) {
      const { text } = await read('quote', (config) => {
        config.style.running_header = false
        ids.forEach((id, i) => (section(config, id).visible = Boolean(mask & (1 << i))))
      })
      markers.forEach((marker, i) => {
        expect(text.includes(marker), `${ids[i]} with mask ${mask}`).toBe(Boolean(mask & (1 << i)))
      })
    }
  }, 120_000)

  it('follows the section order, with the footer always last on the page', async () => {
    const { pages } = await read('quote', (config, model) => {
      config.sections.reverse()
      model.items = model.items.slice(0, 2)
    })
    expect(pages).toHaveLength(1)
    const y = (text: string) => find(pages[0], text).y
    expect(y('TERMS')).toBeLessThan(y('Subtotal'))
    expect(y('Subtotal')).toBeLessThan(y('PREPARED'))
    expect(y('PREPARED')).toBeLessThan(y('Northstar'))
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
    const { pages } = await read('quote', (config) => {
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
      'PREPARED',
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

  it.each([
    [0, 'Received'],
    [2, 'Date'],
  ])('prints a known receiver on signature line %i', async (line, label) => {
    const { pages } = await read('delivery_note', (config, model) => {
      config.receiver_line = line
      model.receivedBy = 'Receiver Person'
    })
    // One item a word: the name starts in the column of the chosen line.
    const items = pages.flatMap((page) => page.items)
    const name = items.find((item) => item.text === 'Receiver')!
    const under = items.find((item) => item.text === label)!
    expect(Math.abs(name.x - under.x)).toBeLessThan(2)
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
    expect(text).toContain('12,087.42')
  })

  it('says so when there are no items', async () => {
    const { text } = await read('quote', (_config, model) => (model.items = []))
    expect(text).toContain('No items')
  })

  it('prints totals while the items are hidden', async () => {
    const { text } = await read('quote', (config) => (section(config, 'items').visible = false))
    expect(text).toContain('12,087.42')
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
      model.reference = ''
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
    const { pages, text } = await read('quote', crowded)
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

describe('the description column', () => {
  const described =
    (description: string, name = 'Field unit'): Edit =>
    (_config, model) => {
      model.items = [{ ...model.items[0], name, description }]
    }

  it.each(['quote', 'delivery_note'] as const)('prints after the item name on a %s', async (type) => {
    const [page] = (await read(type, described('Sealed housing'))).pages
    expect(find(page, 'Description').x).toBeGreaterThan(find(page, 'Item').x)
    expect(find(page, 'Description').x).toBeLessThan(find(page, 'Model').x)
    expect(page.text).toContain('Sealed housing')
  })

  it('keeps the typed line breaks, Arabic included', async () => {
    const [page] = (await read('quote', described('First line\r\nSecond line\nمضخة'))).pages
    expect(find(page, 'Second').y).toBeGreaterThan(find(page, 'First').y)
    expect(find(page, 'Second').x).toBe(find(page, 'First').x)
    expect(page.items.some((item) => item.font.includes('Arabic'))).toBe(true)
  })

  it.each(['  field UNIT ', ''])('prints a dash for %j', async (description) => {
    const [page] = (await read('delivery_note', described(description))).pages
    expect(count(page.text, 'Field unit')).toBe(1)
    expect(page.items.some((item) => item.text === '–')).toBe(true)
  })

  it('can be switched off', async () => {
    const pdf = await read('quote', (config, model) => {
      column(config, 'description').visible = false
      described('Sealed housing')(config, model)
    })
    expect(pdf.text).not.toMatch(/Description|Sealed housing/)
  })

  it('carries a very long text over page breaks', async () => {
    const words = Array.from({ length: 160 }, (_, i) => `w${String(i).padStart(3, '0')}`)
    const long = words.join(' ')
    expect(long.length).toBeGreaterThan(750)
    const pdf = await read('quote', (config, model) => {
      for (const entry of config.item_columns) entry.visible = true
      model.items = manyItems(30)
      model.items[24] = { ...model.items[24], description: long }
    })

    expect(pdf.pages.length).toBeGreaterThan(1)
    for (const word of words) expect(pdf.text).toContain(word)
  })

  it('keeps a text that fills pages clear of the footer', async () => {
    const pdf = await read('delivery_note', (config, model) => {
      config.footer_text = 'Footnote'
      model.items = [{ ...model.items[0], description: Array(200).fill('line').join('\n') }]
    })

    expect(pdf.pages.length).toBeGreaterThan(2)
    expect(pdf.pages.map((page) => count(page.text, 'line')).reduce((a, b) => a + b)).toBe(200)
    for (const page of pdf.pages) {
      const footer = find(page, 'Footnote')
      // Baselines stay above the rule over the footer, with room for descenders.
      for (const item of page.items.filter((entry) => entry.text === 'line')) {
        expect(item.y).toBeLessThan(footer.y - footer.size * 2 - 1)
      }
    }
  })
})
