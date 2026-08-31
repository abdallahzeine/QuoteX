/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  fetchPrintTemplate,
  type DocumentType,
  type PrintPresetConfig,
  type PrintTemplateResponse,
} from '../../api/printTemplates'
import { PrintButton } from './components/PrintButton'
import { PrintDocument } from './components/PrintDocument'
import { PrintPortal } from './components/PrintPortal'
import { usePrintConfig } from './hooks/usePrintConfig'
import { sampleDeliveryNote, sampleInvoice, sampleQuote, sampleSalesOrder } from './samples'
import { ToastProvider } from '../../components/ui/ToastProvider'
import PrintTemplatesPage from '../../pages/PrintTemplatesPage'
const printCss = readFileSync(join(process.cwd(), 'src/features/print/print.css'), 'utf8')

vi.mock('../../api/printTemplates', async () => {
  const actual = await vi.importActual<typeof import('../../api/printTemplates')>('../../api/printTemplates')
  return {
    ...actual,
    fetchPrintTemplate: vi.fn(),
    savePrintTemplate: vi.fn(),
    resetPrintTemplate: vi.fn(),
  }
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

const sectionIds = ['header', 'customer', 'items', 'totals', 'payment_status', 'terms', 'signature', 'footer'] as const
const fieldIds = [
  'company.name',
  'company.email',
  'company.phone',
  'company.website',
  'company.logo',
  'company.tax_code',
  'company.commercial_registration',
  'customer.name',
  'customer.phone',
  'doc.title',
  'doc.number',
  'doc.date',
  'doc.reference',
  'totals.subtotal',
  'totals.tax',
  'totals.total',
]
const columnIds = ['index', 'name', 'description', 'quantity', 'unit_price', 'total_price'] as const

function factoryConfig(documentType: DocumentType = 'quote'): PrintPresetConfig {
  const title = {
    quote: 'QUOTE',
    sales_order: 'SALES ORDER',
    delivery_note: 'DELIVERY NOTE',
    invoice: 'INVOICE',
  }[documentType]
  const numberLabel = {
    quote: 'Quote #',
    sales_order: 'Order ',
    delivery_note: 'Delivery ',
    invoice: 'Invoice ',
  }[documentType]
  const customerLabel = {
    quote: 'Quote To:',
    sales_order: 'Sold To:',
    delivery_note: 'Deliver To:',
    invoice: 'Bill To:',
  }[documentType]

  return {
    version: 1,
    document_type: documentType,
    title,
    number_label: numberLabel,
    sections: sectionIds.map((id) => ({
      id,
      visible:
        id === 'payment_status'
          ? documentType === 'invoice'
          : id === 'signature'
            ? documentType === 'delivery_note'
            : id === 'footer'
              ? true
              : documentType !== 'delivery_note' || (id !== 'totals' && id !== 'terms'),
      ...(id === 'customer' ? { label: customerLabel } : {}),
    })),
    fields: Object.fromEntries(
      fieldIds.map((id) => [
        id,
        {
          visible: id !== 'doc.reference' || documentType !== 'quote',
          label:
            id === 'customer.name'
              ? 'Customer:'
              : id === 'customer.phone'
                ? 'Phone:'
                : id === 'doc.date'
                  ? 'Release date:'
                  : id === 'totals.subtotal'
                    ? 'Subtotal:'
                    : id === 'totals.tax'
                      ? 'Tax:'
                      : id === 'totals.total'
                        ? 'Total:'
                        : null,
        },
      ]),
    ),
    item_columns: columnIds.map((id) => ({
      id,
      visible: documentType !== 'delivery_note' || (id !== 'unit_price' && id !== 'total_price'),
      label: {
        index: '#',
        name: 'Item Name',
        description: 'Description',
        quantity: 'Qty',
        unit_price: 'Unit Price',
        total_price: 'Total',
      }[id],
    })),
    custom_blocks: [],
  }
}



function templateResponse(
  config: PrintPresetConfig,
  customized = false,
): PrintTemplateResponse {
  return {
    document_type: config.document_type,
    config,
    is_factory: !customized,
    config_version: 1,
    id: customized ? 1 : null,
    created_at: customized ? '2025-04-01T00:00:00Z' : null,
    updated_at: customized ? '2025-04-01T00:00:00Z' : null,
  }
}

function HookProbe({ documentType }: { documentType: DocumentType }) {
  const { config, loading } = usePrintConfig(documentType)
  if (loading) return <span data-testid="hook-loading">loading</span>
  return <span data-testid="hook-title">{config?.title ?? 'none'}</span>
}

describe('print configuration resolution', () => {
  it('resolves factory defaults and saved customizations through usePrintConfig', async () => {
    const factory = factoryConfig('quote')
    vi.mocked(fetchPrintTemplate).mockResolvedValueOnce({
      data: templateResponse(factory),
    } as never)
    const { unmount } = render(<HookProbe documentType="quote" />)
    await waitFor(() => expect(screen.getByTestId('hook-title')).toHaveTextContent('QUOTE'))
    unmount()

    vi.mocked(fetchPrintTemplate).mockResolvedValueOnce({
      data: templateResponse({ ...factory, title: 'BRANDED QUOTE' }, true),
    } as never)
    render(<HookProbe documentType="quote" />)
    await waitFor(() => expect(screen.getByTestId('hook-title')).toHaveTextContent('BRANDED QUOTE'))
  })
})

describe('factory print layouts', () => {
  it('renders the quote factory layout with all columns, totals, and terms', () => {
    const { container } = render(<PrintDocument config={factoryConfig('quote')} model={sampleQuote} />)
    expect(container).toHaveTextContent('QUOTE')
    expect(container).toHaveTextContent('Quote To:')
    for (const label of ['#', 'Item Name', 'Description', 'Qty', 'Unit Price', 'Total']) {
      expect(container).toHaveTextContent(label)
    }
    expect(container).toHaveTextContent('Subtotal:')
    expect(container).toHaveTextContent('Tax 15%')
    expect(container).toHaveTextContent('Total:')
    expect(container).toHaveTextContent('This document is valid for 14 days')
  })

  it('renders delivery notes with four columns, no totals, and the signature grid', () => {
    const { container } = render(
      <PrintDocument config={factoryConfig('delivery_note')} model={sampleDeliveryNote} />,
    )
    expect(container).toHaveTextContent('DELIVERY NOTE')
    expect(container).toHaveTextContent('Deliver To:')
    const headers = [...container.querySelectorAll('thead th')].map((header) => header.textContent?.trim())
    expect(headers).toEqual(['#', 'Item Name', 'Description', 'Qty'])
    expect(headers).not.toContain('Unit Price')
    expect(headers).not.toContain('Total')
    expect(container.querySelector('tfoot')).toBeNull()
    expect(container).toHaveTextContent('Received by')
    expect(container).toHaveTextContent('Signature')
    expect(container).toHaveTextContent('Date')
  })

  it('renders invoice payment status and sales-order references', () => {
    const invoice = render(<PrintDocument config={factoryConfig('invoice')} model={sampleInvoice} />)
    expect(invoice.container).toHaveTextContent('INVOICE')
    expect(invoice.container).toHaveTextContent('Bill To:')
    expect(invoice.container).toHaveTextContent('Payment status: UNPAID')
    invoice.unmount()

    const salesOrder = render(
      <PrintDocument
        config={factoryConfig('sales_order')}
        model={{ ...sampleSalesOrder, reference: 'Quote #N' }}
      />,
    )
    expect(salesOrder.container).toHaveTextContent('SALES ORDER')
    expect(salesOrder.container).toHaveTextContent('Sold To:')
    expect(salesOrder.container).toHaveTextContent('Quote #N')
  })

  it('honors visibility and custom labels', () => {
    const config = factoryConfig('quote')
    config.sections = config.sections.map((section) =>
      section.id === 'totals' ? { ...section, visible: false } : section,
    )
    config.fields['company.email'] = { visible: false, label: null }
    config.fields['customer.name'] = { visible: true, label: 'Client' }
    const { container } = render(<PrintDocument config={config} model={sampleQuote} />)
    expect(container.querySelector('tfoot')).toBeNull()
    expect(container).not.toHaveTextContent('hello@northstar.example')
    expect(container).toHaveTextContent('Client')
  })

  it('uses item-column and section ordering from the config', () => {
    const config = factoryConfig('quote')
    config.item_columns = [
      config.item_columns[2],
      config.item_columns[0],
      config.item_columns[1],
      ...config.item_columns.slice(3),
    ]
    config.sections = [
      config.sections[1],
      config.sections[0],
      ...config.sections.slice(2),
    ]
    const { container } = render(<PrintDocument config={config} model={sampleQuote} />)
    const headers = [...container.querySelectorAll('thead th')].map((header) => header.textContent?.trim())
    expect(headers.slice(0, 3)).toEqual(['Description', '#', 'Item Name'])
    const text = container.textContent ?? ''
    expect(text.indexOf('Quote To:')).toBeLessThan(text.indexOf('QUOTE'))
  })

  it('renders custom blocks as escaped text at their placement', () => {
    const config = factoryConfig('quote')
    config.custom_blocks = [{
      id: 'thanks',
      placement: 'items_after',
      title: 'Thank you',
      content: '<b>x</b>',
      order: 0,
    }]
    const { container } = render(<PrintDocument config={config} model={sampleQuote} />)
    expect(container).toHaveTextContent('Thank you')
    expect(container).toHaveTextContent('<b>x</b>')
    expect(container.querySelector('.qp-custom-block b')).toBeNull()
    const itemsTable = container.querySelector('.qp-items-table')
    const block = container.querySelector('.qp-custom-block')
    expect(itemsTable?.compareDocumentPosition(block as Node) ?? 0).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  })
})

describe('print template editor', () => {
  const savedQuote = { ...factoryConfig('quote'), title: 'SAVED A' }

  beforeEach(() => {
    vi.mocked(fetchPrintTemplate).mockImplementation((documentType: DocumentType) => {
      const customized = documentType === 'quote'
      const config = documentType === 'quote'
        ? savedQuote
        : { ...factoryConfig(documentType), title: documentType.toUpperCase() }
      return Promise.resolve({
        data: templateResponse(config, customized),
      } as never)
    })
  })

  it('lists all four built-in templates once and opens the editor', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <PrintTemplatesPage />
      </ToastProvider>,
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Edit Quote template' })).toBeInTheDocument())
    for (const label of ['Quote', 'Sales Order', 'Delivery Note', 'Invoice']) {
      expect(screen.getByRole('button', { name: `Edit ${label} template` })).toBeInTheDocument()
    }
    expect(screen.queryByRole('button', { name: 'Add preset' })).toBeNull()
    expect(screen.queryByTestId('print-preview')).toBeNull()
    expect(screen.getByText('Customized')).toBeInTheDocument()
    expect(screen.getAllByText('Default')).toHaveLength(3)

    await user.click(screen.getByRole('button', { name: 'Edit Quote template' }))
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('SAVED A'))
  })

  it('keeps unsaved editor changes local while usePrintConfig still resolves saved data', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <>
          <PrintTemplatesPage />
          <HookProbe documentType="quote" />
        </>
      </ToastProvider>,
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Edit Quote template' })).toBeInTheDocument())
    await waitFor(() => expect(screen.getByTestId('hook-title')).toHaveTextContent('SAVED A'))
    await user.click(screen.getByRole('button', { name: 'Edit Quote template' }))
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('SAVED A'))

    const unitPriceVisibility = screen.getByRole('checkbox', { name: 'Unit price visibility' })
    expect(unitPriceVisibility).toBeChecked()
    await user.click(unitPriceVisibility)
    expect(unitPriceVisibility).not.toBeChecked()
    expect(screen.getByTestId('hook-title')).toHaveTextContent('SAVED A')
    const headers = [...screen
      .getByTestId('print-preview')
      .querySelectorAll('thead th')]
      .map((header) => header.textContent?.trim())
    expect(headers).not.toContain('Unit Price')
  })

  it('toggles sections and updates the preview from the Sections tab', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <PrintTemplatesPage />
      </ToastProvider>,
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Edit Quote template' })).toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Edit Quote template' }))
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('SAVED A'))

    await user.click(screen.getByRole('tab', { name: 'Sections' }))
    const totalsVisibility = screen.getByRole('checkbox', { name: 'Totals visibility' })
    expect(totalsVisibility).toBeChecked()
    await user.click(totalsVisibility)
    expect(totalsVisibility).not.toBeChecked()
    await waitFor(() => expect(screen.getByTestId('print-preview').querySelector('tfoot')).toBeNull())

    const customerHeading = screen.getByRole('textbox', { name: 'Customer block heading label' })
    await user.clear(customerHeading)
    await user.type(customerHeading, 'Sold To:')
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('Sold To:'))
  })

  it('toggles fields, edits labels and the heading text from the Fields tab', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <PrintTemplatesPage />
      </ToastProvider>,
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Edit Quote template' })).toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Edit Quote template' }))
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('SAVED A'))

    await user.click(screen.getByRole('tab', { name: 'Fields' }))

    const emailVisibility = screen.getByRole('checkbox', { name: 'Email visibility' })
    expect(emailVisibility).toBeChecked()
    await user.click(emailVisibility)
    expect(emailVisibility).not.toBeChecked()
    await waitFor(() =>
      expect(screen.getByTestId('print-preview')).not.toHaveTextContent('hello@northstar.example'),
    )

    const customerNameLabel = screen.getByRole('textbox', { name: 'Customer name label' })
    await user.clear(customerNameLabel)
    await user.type(customerNameLabel, 'Client')
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('Client'))

    const titleText = screen.getByRole('textbox', { name: 'Document title text' })
    await user.clear(titleText)
    await user.type(titleText, 'MY QUOTE')
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('MY QUOTE'))
  })

  it('adds, edits, reorders, and removes custom text blocks', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <PrintTemplatesPage />
      </ToastProvider>,
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Edit Quote template' })).toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Edit Quote template' }))
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('SAVED A'))

    await user.click(screen.getByRole('tab', { name: 'Text blocks' }))
    expect(screen.getByText(/No custom text blocks/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Add text block' }))
    const titleInput = screen.getByRole('textbox', { name: 'Text block 1 title' })
    const contentTextarea = screen.getByRole('textbox', { name: 'Text block 1 content' })
    await user.clear(titleInput)
    await user.type(titleInput, 'Thank you')
    await user.type(contentTextarea, 'We appreciate your business.')
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('Thank you'))
    expect(screen.getByTestId('print-preview')).toHaveTextContent('We appreciate your business.')

    await user.click(screen.getByRole('button', { name: 'Add text block' }))
    const secondTitle = screen.getByRole('textbox', { name: 'Text block 2 title' })
    await user.clear(secondTitle)
    await user.type(secondTitle, 'Bank details')
    await waitFor(() => expect(screen.getByTestId('print-preview')).toHaveTextContent('Bank details'))

    await user.click(screen.getByRole('button', { name: 'Move text block 1 down' }))
    const listItems = screen.getAllByRole('listitem')
    expect(listItems[0].querySelector('input')?.value).toBe('Bank details')
    expect(listItems[1].querySelector('input')?.value).toBe('Thank you')

    await user.click(screen.getByRole('button', { name: 'Delete text block 1' }))
    await waitFor(() => expect(screen.getByTestId('print-preview')).not.toHaveTextContent('Bank details'))
    expect(screen.getByTestId('print-preview')).toHaveTextContent('Thank you')
    expect(screen.queryByRole('textbox', { name: 'Text block 2 title' })).toBeNull()
  })
})

describe('print controls and portal', () => {
  it('disables PrintButton until the document is ready', () => {
    const onClick = vi.fn()
    const { rerender } = render(<PrintButton disabled onClick={onClick} />)
    expect(screen.getByRole('button', { name: 'Print' })).toBeDisabled()
    rerender(<PrintButton disabled={false} onClick={onClick} />)
    expect(screen.getByRole('button', { name: 'Print' })).toBeEnabled()
  })

  it('calls window.print without navigation', async () => {
    const user = userEvent.setup()
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined)
    const pathname = window.location.pathname
    render(<PrintButton onClick={() => window.print()} />)
    await user.click(screen.getByRole('button', { name: 'Print' }))
    expect(print).toHaveBeenCalledTimes(1)
    expect(window.location.pathname).toBe(pathname)
    print.mockRestore()
  })

  it('places PrintPortal directly under body and keeps the app hidden by print CSS', async () => {
    render(<PrintPortal ready><span>Printable content</span></PrintPortal>)
    await waitFor(() => expect(document.body.querySelector('.print-portal')).not.toBeNull())
    const portal = document.body.querySelector('.print-portal')
    expect(portal?.parentElement).toBe(document.body)
    expect(portal).toHaveTextContent('Printable content')
    expect(printCss).toMatch(/body\s*>\s*\*\s*:not\(\.print-portal\)/)
    expect(printCss).toMatch(/\.print-portal\s*\{[\s\S]*position:\s*static/)
  })
})
