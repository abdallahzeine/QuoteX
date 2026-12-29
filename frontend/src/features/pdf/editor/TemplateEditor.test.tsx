import { AxiosError, AxiosHeaders } from 'axios'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BrowserRouter, Link, MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  fetchPrintTemplate,
  resetPrintTemplate,
  savePrintTemplate,
  type DocumentType,
  type TemplateConfig,
} from '../../../api/printTemplates'
import { ToastProvider } from '../../../components/ui/ToastProvider'
import PrintTemplatesPage from '../../../pages/PrintTemplatesPage'
import { loadPdfjs } from '../../../shared/pdfjs'
import { fakePdfjs, testConfig, testModel, testResponse } from '../components/testSupport'
import { renderPdf } from '../render/client'
import { sampleModelFor } from '../samples'

vi.mock('../../../api/printTemplates', () => ({
  fetchPrintTemplate: vi.fn(),
  savePrintTemplate: vi.fn(),
  resetPrintTemplate: vi.fn(),
}))
vi.mock('../render/client', () => ({ renderPdf: vi.fn(), pdfFileName: () => 'sample.pdf' }))
vi.mock('../samples', () => ({ sampleModelFor: vi.fn() }))
vi.mock('../../../shared/pdfjs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../shared/pdfjs')>()),
  loadPdfjs: vi.fn(),
}))

const models = {
  quote: testModel('quote'),
  delivery_note: testModel('delivery_note'),
}

beforeEach(() => {
  vi.mocked(sampleModelFor).mockImplementation((type: DocumentType) => models[type])
  vi.mocked(loadPdfjs).mockResolvedValue(fakePdfjs(1) as never)
  vi.mocked(renderPdf).mockResolvedValue(new Uint8Array([1]))
  vi.mocked(fetchPrintTemplate).mockImplementation(
    async (type) => ({ data: testResponse(testConfig(type), type === 'quote') }) as never,
  )
  vi.mocked(savePrintTemplate).mockImplementation(
    async (_, config) => ({ data: testResponse(structuredClone(config), true) }) as never,
  )
  vi.mocked(resetPrintTemplate).mockResolvedValue({} as never)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

type User = ReturnType<typeof userEvent.setup>

function page() {
  return (
    <ToastProvider>
      <Link to="/quotes/">Quotes link</Link>
      <Routes>
        <Route path="/settings/print-templates/" element={<PrintTemplatesPage />} />
        <Route path="*" element={<p>Somewhere else</p>} />
      </Routes>
    </ToastProvider>
  )
}

async function openEditor(user: User, name = 'Quote') {
  await user.click(await screen.findByRole('button', { name: `Edit ${name} template` }))
}

async function setup(tab?: string) {
  const user = userEvent.setup()
  const view = render(
    <MemoryRouter initialEntries={['/settings/print-templates/']}>{page()}</MemoryRouter>,
  )
  await openEditor(user)
  if (tab) await user.click(screen.getByRole('tab', { name: tab }))
  return { ...view, user }
}

async function save(user: User): Promise<TemplateConfig> {
  await user.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(savePrintTemplate).toHaveBeenCalled())
  const [type, config] = vi.mocked(savePrintTemplate).mock.lastCall!
  expect(type).toBe('quote')
  return config
}

const button = (name: string) => screen.getByRole('button', { name })
const checkbox = (name: string) => screen.getByRole('checkbox', { name })
const textbox = (name: string) => screen.getByRole('textbox', { name })

async function retype(user: User, element: HTMLElement, text: string) {
  await user.clear(element)
  if (text) await user.type(element, text)
}

describe('template list', () => {
  it('lists both templates and opens one', async () => {
    const user = userEvent.setup()
    render(<MemoryRouter initialEntries={['/settings/print-templates/']}>{page()}</MemoryRouter>)

    expect(await screen.findByText('PDF Templates')).toBeInTheDocument()
    for (const name of ['Quote', 'Delivery Note']) {
      expect(button(`Edit ${name} template`)).toBeInTheDocument()
    }
    expect(screen.getByText('Customized')).toBeInTheDocument()
    expect(screen.getAllByText('Default')).toHaveLength(1)

    await openEditor(user, 'Delivery Note')
    expect(screen.getByText('Edit PDF Template')).toBeInTheDocument()
    await waitFor(() => expect(sampleModelFor).toHaveBeenCalledWith('delivery_note'))
  })

  it('can retry when the templates do not load', async () => {
    vi.mocked(fetchPrintTemplate).mockRejectedValueOnce(new Error('offline'))
    const user = userEvent.setup()
    render(<MemoryRouter initialEntries={['/settings/print-templates/']}>{page()}</MemoryRouter>)
    await user.click(await screen.findByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('button', { name: 'Edit Quote template' })).toBeInTheDocument()
  })
})

describe('template editor tabs', () => {
  it('moves between tabs with the arrow keys', async () => {
    const { user } = await setup()
    await user.click(screen.getByRole('tab', { name: 'Columns' }))
    await user.keyboard('{ArrowLeft}')
    expect(screen.getByRole('tab', { name: 'Details' })).toHaveFocus()
    expect(screen.getByRole('tab', { name: 'Details' })).toHaveAttribute('aria-selected', 'true')
  })

  it('edits columns: hide, relabel, reorder by keyboard, remove and add', async () => {
    const { user } = await setup('Columns')
    await user.click(checkbox('Show Row number'))
    await retype(user, textbox('Item name header'), 'Product')

    button('Move Quantity up').focus()
    await user.keyboard('{Enter}')
    await user.keyboard('{Enter}')
    // At the top the button stays focused and does nothing.
    expect(button('Move Quantity up')).toHaveFocus()
    expect(button('Move Quantity up')).toHaveAttribute('aria-disabled', 'true')
    await user.keyboard('{Enter}')

    await user.click(button('Remove Row number'))
    await user.click(button('Add Unit price column'))
    await user.click(button('Blank column'))
    await retype(user, textbox('Custom column 1 header'), 'Notes')

    const config = await save(user)
    expect(config.item_columns).toEqual([
      { id: 'quantity', visible: true, label: 'Qty' },
      { id: 'name', visible: true, label: 'Product' },
      { id: 'unit_price', visible: true, label: 'Unit price' },
      { id: expect.stringMatching(/^custom-/), visible: true, label: 'Notes' },
    ])
  })

  it('edits sections: hide, relabel and reorder, with the footer fixed', async () => {
    const { user } = await setup('Sections')
    await user.click(checkbox('Show Totals'))
    await retype(user, textbox('Customer heading'), 'Client')
    await user.click(button('Move Items table up'))
    expect(screen.queryByRole('button', { name: 'Move Footer up' })).toBeNull()

    const config = await save(user)
    expect(config.sections.map((section) => section.id)).toEqual([
      'header',
      'items',
      'customer',
      'totals',
      'terms',
      'signature',
      'footer',
    ])
    expect(config.sections.find((section) => section.id === 'totals')?.visible).toBe(false)
    expect(config.sections.find((section) => section.id === 'customer')?.label).toBe('Client')
  })

  it('edits fields, the title and the number label', async () => {
    const { user } = await setup('Fields')
    await retype(user, textbox('Document title text'), 'Offer')
    await retype(user, textbox('Number label'), 'Offer no.')
    await user.click(checkbox('Show Company address'))
    await user.click(checkbox('Show Page number'))

    const config = await save(user)
    expect(config.title).toBe('Offer')
    expect(config.number_label).toBe('Offer no.')
    expect(config.fields['company.address'].visible).toBe(false)
    expect(config.fields['doc.page_number'].visible).toBe(false)
    expect(screen.getAllByRole('checkbox')).toHaveLength(19)
  })

  it('adds, edits, places, reorders and removes text blocks', async () => {
    const { user } = await setup('Text blocks')
    await user.click(button('Add text block'))
    await user.click(button('Add text block'))
    await retype(user, textbox('Title of text block 1'), 'First')
    await retype(user, textbox('Title of text block 2'), 'Second')
    await user.type(textbox('Text of text block 2'), 'Bank details')
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Place of text block 2' }),
      'terms_before',
    )
    await user.click(button('Move text block 2 up'))
    expect(textbox('Title of text block 1')).toHaveValue('Second')

    let config = await save(user)
    expect(config.custom_blocks).toMatchObject([
      { title: 'Second', content: 'Bank details', placement: 'terms_before', order: 0 },
      { title: 'First', placement: 'items_after', order: 1 },
    ])

    await user.click(button('Remove text block 1'))
    config = await save(user)
    expect(config.custom_blocks.map((block) => block.title)).toEqual(['First'])

    for (let count = 1; count < 8; count += 1) await user.click(button('Add text block'))
    expect(button('Add text block')).toBeDisabled()
  })

  it('edits every design option', async () => {
    const { user } = await setup('Design')
    expect(screen.getAllByRole('radio')).toHaveLength(9)
    await user.click(screen.getByRole('radio', { name: 'Forest' }))
    await user.type(textbox('Accent colour'), '#AA3300')
    const choose = (name: string, value: string) =>
      user.selectOptions(screen.getByRole('combobox', { name }), value)
    await choose('Font', 'serif')
    await choose('Page size', 'letter')
    await choose('Density', 'compact')
    await choose('Table style', 'primary-header')
    await choose('Header layout', 'centered')
    await choose('Logo size', 'large')
    await user.click(checkbox('Running header on page 2 and later'))

    const config = await save(user)
    expect(config.style).toEqual({
      theme: 'forest',
      accent_color: '#aa3300',
      font: 'serif',
      page_size: 'letter',
      density: 'compact',
      table_style: 'primary-header',
      header_layout: 'centered',
      logo_size: 'large',
      running_header: false,
    })
  })

  it('keeps the last whole accent colour and can go back to the theme colour', async () => {
    const { user } = await setup('Design')
    fireEvent.input(screen.getByLabelText('Pick accent colour'), { target: { value: '#112233' } })
    expect(textbox('Accent colour')).toHaveValue('#112233')

    fireEvent.change(textbox('Accent colour'), { target: { value: '#44' } })
    expect(screen.getByText(/Enter a colour as #rrggbb/)).toBeInTheDocument()
    expect((await save(user)).style.accent_color).toBe('#112233')

    await user.click(button('Use theme colour'))
    expect((await save(user)).style.accent_color).toBeNull()
  })

  it('edits every detail option', async () => {
    const { user } = await setup('Details')
    await user.type(textbox('Currency'), 'SAR')
    await retype(user, screen.getByRole('spinbutton', { name: 'Due days' }), '45')
    await retype(user, textbox('Terms text'), 'Pay in {{days} days')
    await user.type(textbox('Footer text'), 'Thank you')
    await user.type(textbox('Watermark'), 'DRAFT')
    await retype(user, textbox('Signature label 1'), 'Accepted by')
    await user.click(button('Remove signature label 3'))
    await user.click(button('Add signature label'))
    await user.type(textbox('Signature label 3'), 'Stamp')
    await user.click(button('Add signature label'))
    expect(button('Add signature label')).toBeDisabled()
    await user.click(button('Remove signature label 4'))

    let config = await save(user)
    expect(config).toMatchObject({
      currency: 'SAR',
      due_days: 45,
      terms_text: 'Pay in {days} days',
      footer_text: 'Thank you',
      watermark: 'DRAFT',
      signature_labels: ['Accepted by', 'Signature', 'Stamp'],
    })

    await user.clear(screen.getByRole('spinbutton', { name: 'Due days' }))
    config = await save(user)
    expect(config.due_days).toBeNull()
  })
})

describe('what each document can print', () => {
  async function open(name: string) {
    const user = userEvent.setup()
    render(<MemoryRouter initialEntries={['/settings/print-templates/']}>{page()}</MemoryRouter>)
    await openEditor(user, name)
    return user
  }
  const tab = (user: User, name: string) => user.click(screen.getByRole('tab', { name }))

  it('offers a delivery note no money, and a choice of the receiver line', async () => {
    const user = await open('Delivery Note')
    await tab(user, 'Columns')
    expect(screen.queryByRole('button', { name: /add unit price column/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /add line total column/i })).toBeNull()
    await tab(user, 'Sections')
    expect(screen.queryByRole('checkbox', { name: 'Show Totals' })).toBeNull()
    await tab(user, 'Fields')
    expect(screen.queryByRole('checkbox', { name: 'Show Subtotal' })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'Totals' })).toBeNull()
    expect(checkbox('Show Reference')).toBeInTheDocument()
    expect(checkbox('Show Due date')).toBeInTheDocument()
    await tab(user, 'Text blocks')
    await user.click(button('Add text block'))
    expect(screen.queryByRole('option', { name: 'After totals' })).toBeNull()
    await tab(user, 'Details')
    expect(screen.queryByRole('textbox', { name: 'Currency' })).toBeNull()

    const line = screen.getByRole('combobox', { name: "Receiver's name goes on" })
    expect(line).toHaveValue('0')
    await user.selectOptions(line, 'Signature')
    // The choice stays with its line when an earlier one goes.
    await user.click(button('Remove signature label 1'))
    expect(line).toHaveValue('0')
    await user.click(button('Save'))
    await waitFor(() => expect(savePrintTemplate).toHaveBeenCalled())
    expect(vi.mocked(savePrintTemplate).mock.lastCall![1]).toMatchObject({
      signature_labels: ['Signature', 'Date'],
      receiver_line: 0,
    })
  })

  it('offers a quote no reference and no receiver line', async () => {
    const user = await open('Quote')
    await tab(user, 'Fields')
    expect(screen.queryByRole('checkbox', { name: 'Show Reference' })).toBeNull()
    expect(checkbox('Show Subtotal')).toBeInTheDocument()
    await tab(user, 'Details')
    expect(screen.queryByRole('combobox', { name: "Receiver's name goes on" })).toBeNull()
    expect(textbox('Currency')).toBeInTheDocument()
  })
})

describe('saving and resetting', () => {
  it('keeps changes local until saved', async () => {
    const { user } = await setup('Details')
    expect(screen.queryByText('Unsaved changes')).toBeNull()
    await user.type(textbox('Watermark'), 'DRAFT')
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
    expect(savePrintTemplate).not.toHaveBeenCalled()

    await save(user)
    await waitFor(() => expect(screen.queryByText('Unsaved changes')).toBeNull())
    await user.click(button('Back to list'))
    await openEditor(user)
    await user.click(screen.getByRole('tab', { name: 'Details' }))
    expect(textbox('Watermark')).toHaveValue('DRAFT')
  })

  it('shows the backend validation errors and keeps the draft', async () => {
    const response = {
      status: 400,
      statusText: 'Bad Request',
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: {
        detail: 'Invalid print template configuration.',
        errors: ['watermark contains forbidden markup', 'title is too long'],
      },
    }
    vi.mocked(savePrintTemplate).mockRejectedValue(
      new AxiosError('Bad Request', '400', undefined, undefined, response),
    )
    const { user } = await setup('Details')
    await user.type(textbox('Watermark'), 'x')
    await save(user)

    const summary = (await screen.findByText('The template was not saved.')).parentElement!
    expect(within(summary).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'watermark contains forbidden markup',
      'title is too long',
    ])
    expect(textbox('Watermark')).toHaveValue('x')
  })

  it('resets to the default after confirmation', async () => {
    const { user } = await setup('Details')
    await user.type(textbox('Watermark'), 'DRAFT')
    await user.click(button('Reset to default'))
    let dialog = within(screen.getByRole('dialog', { name: 'Reset template to default?' }))
    await user.click(dialog.getByRole('button', { name: 'Cancel' }))
    expect(resetPrintTemplate).not.toHaveBeenCalled()
    expect(textbox('Watermark')).toHaveValue('DRAFT')

    await user.click(button('Reset to default'))
    dialog = within(screen.getByRole('dialog', { name: 'Reset template to default?' }))
    await user.click(dialog.getByRole('button', { name: 'Reset' }))
    await waitFor(() => expect(textbox('Watermark')).toHaveValue(''))
    expect(resetPrintTemplate).toHaveBeenCalledWith('quote')
    expect(screen.queryByText('Unsaved changes')).toBeNull()
  })
})

describe('leaving with unsaved changes', () => {
  const discardDialog = () => screen.queryByRole('dialog', { name: 'Discard unsaved changes?' })
  const answer = (user: User, name: string) =>
    user.click(within(discardDialog()!).getByRole('button', { name }))

  async function dirty() {
    const view = await setup('Details')
    await view.user.type(textbox('Watermark'), 'x')
    return view
  }

  it('asks before going back to the list', async () => {
    const { user } = await dirty()
    await user.click(button('Back to list'))
    await answer(user, 'Keep editing')
    expect(discardDialog()).toBeNull()
    expect(textbox('Watermark')).toHaveValue('x')

    await user.click(button('Back to list'))
    await answer(user, 'Discard changes')
    expect(button('Edit Quote template')).toBeInTheDocument()
  })

  it('asks before following an in-app link', async () => {
    const { user } = await dirty()
    await user.click(screen.getByRole('link', { name: 'Quotes link' }))
    expect(screen.queryByText('Somewhere else')).toBeNull()
    await answer(user, 'Discard changes')
    expect(await screen.findByText('Somewhere else')).toBeInTheDocument()
  })

  it('warns before the tab closes, only while there are changes', async () => {
    const leaveEvent = () => {
      const event = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(event)
      return event.defaultPrevented
    }
    const { user } = await setup('Details')
    expect(leaveEvent()).toBe(false)
    await user.type(textbox('Watermark'), 'x')
    expect(leaveEvent()).toBe(true)
  })

  it('holds back the browser Back button', async () => {
    window.history.replaceState({ idx: 0 }, '', '/')
    window.history.pushState({ idx: 1 }, '', '/settings/print-templates/')
    const user = userEvent.setup()
    render(<BrowserRouter>{page()}</BrowserRouter>)
    await openEditor(user)
    await user.click(screen.getByRole('tab', { name: 'Details' }))
    await user.type(textbox('Watermark'), 'x')

    act(() => window.history.back())
    await waitFor(() => expect(discardDialog()).not.toBeNull())
    await waitFor(() => expect(window.location.pathname).toBe('/settings/print-templates/'))
    expect(screen.queryByText('Somewhere else')).toBeNull()
    await answer(user, 'Keep editing')
    expect(textbox('Watermark')).toHaveValue('x')

    act(() => window.history.back())
    await waitFor(() => expect(discardDialog()).not.toBeNull())
    await waitFor(() => expect(window.location.pathname).toBe('/settings/print-templates/'))
    await answer(user, 'Discard changes')
    expect(await screen.findByText('Somewhere else')).toBeInTheDocument()
  })
})

describe('live preview', () => {
  it('renders the latest draft over the sample data, debounced', async () => {
    const { user } = await setup('Details')
    await waitFor(() => expect(renderPdf).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('1 page')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Template preview' })).toBeInTheDocument()

    await user.type(textbox('Watermark'), 'DRAFT')
    await waitFor(() => expect(renderPdf).toHaveBeenCalledTimes(2))
    const [input] = vi.mocked(renderPdf).mock.lastCall!
    expect(input.config.watermark).toBe('DRAFT')
    expect(input.model).toBe(models.quote)
  })

  it('aborts a render that is out of date and keeps the old pages meanwhile', async () => {
    const { user } = await setup('Details')
    expect(await screen.findByText('1 page')).toBeInTheDocument()

    const signals: AbortSignal[] = []
    vi.mocked(renderPdf).mockImplementation((_, options) => {
      signals.push(options!.signal!)
      return new Promise(() => {})
    })
    await user.type(textbox('Watermark'), 'A')
    await waitFor(() => expect(signals).toHaveLength(1))
    expect(screen.getByRole('img', { name: 'Page 1 of 1' })).toBeInTheDocument()

    await user.type(textbox('Watermark'), 'B')
    expect(signals[0].aborted).toBe(true)
    await waitFor(() => expect(signals).toHaveLength(2))
    expect(signals[1].aborted).toBe(false)
  })
})
