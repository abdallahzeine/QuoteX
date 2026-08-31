import { Fragment, type ReactNode } from 'react'
import type {
  PrintPresetConfig,
  PrintPresetCustomBlock,
  PrintPresetCustomBlockPlacement,
  PrintPresetItemColumn,
  PrintPresetSection,
} from '../../../api/printTemplates'
import { formatDate, formatMoney } from '../../../shared/format'

const ITEMS_PER_PAGE = 9

export type PrintDocumentItem = {
  id: number
  name: string
  description: string
  quantity: number
  unit_price?: string | number
  total_price?: string | number
}

export type PrintDocumentCompany = {
  name: string
  email: string
  phone: string
  website: string
  logo: string | null
  taxCode: string
  commercialReg: string
}

export type PrintDocumentCustomer = {
  name: string
  phone: string
}

export type PrintDocumentTotals = {
  subtotal: string
  /** A preformatted tax label, for example "Tax 15%". */
  taxLabel: string | null
  taxAmount: string
  total: string
}

export type PrintViewModel = {
  number: string | number
  date: string | null
  reference?: ReactNode
  company: PrintDocumentCompany
  customer: PrintDocumentCustomer
  items: PrintDocumentItem[]
  totals: PrintDocumentTotals | null
  terms: string[]
  paymentStatus?: 'PAID' | 'UNPAID'
}

export type PrintDocumentProps = {
  config: PrintPresetConfig
  model: PrintViewModel
}

type PageSlice = {
  items: { item: PrintDocumentItem; global_counter: number }[]
  page_number: number
  total_pages: number
  is_last_page: boolean
}

type OrderedCustomBlock = {
  block: PrintPresetCustomBlock
  originalIndex: number
}

function preparePages(items: PrintDocumentItem[]): PageSlice[] {
  if (items.length === 0) {
    return [{ items: [], page_number: 1, total_pages: 1, is_last_page: true }]
  }

  const total_pages = Math.ceil(items.length / ITEMS_PER_PAGE)
  const pages: PageSlice[] = []
  for (let page_num = 1; page_num <= total_pages; page_num += 1) {
    const start = (page_num - 1) * ITEMS_PER_PAGE
    const slice = items.slice(start, start + ITEMS_PER_PAGE)
    pages.push({
      items: slice.map((item, index) => ({ item, global_counter: start + index + 1 })),
      page_number: page_num,
      total_pages,
      is_last_page: page_num === total_pages,
    })
  }
  return pages
}

function fieldVisible(config: PrintPresetConfig, fieldId: string) {
  return config.fields[fieldId]?.visible === true
}

function fieldLabel(config: PrintPresetConfig, fieldId: string, fallback: string) {
  return config.fields[fieldId]?.label || fallback
}

function columnWidth(columnId: string) {
  const widths: Record<string, string> = {
    index: '5%',
    name: '20%',
    description: '35%',
    quantity: '10%',
    unit_price: '15%',
    total_price: '15%',
  }
  return widths[columnId] ?? '15%'
}

function columnClass(columnId: string) {
  if (columnId === 'quantity') return 'qp-text-center'
  if (columnId === 'unit_price' || columnId === 'total_price') return 'qp-text-right'
  return ''
}

function itemValue(
  column: PrintPresetItemColumn,
  item: PrintDocumentItem,
  globalCounter: number,
): ReactNode {
  switch (column.id) {
    case 'index':
      return globalCounter
    case 'name':
      return item.name
    case 'description':
      return item.description
    case 'quantity':
      return item.quantity
    case 'unit_price':
      return formatMoney(item.unit_price ?? '')
    case 'total_price':
      return formatMoney(item.total_price ?? '')
    default:
      // Custom columns render only a header label and blank cells.
      return null
  }
}

export function PrintDocument({ config, model }: PrintDocumentProps) {
  const itemColumns = config.item_columns.filter((column) => column.visible)
  const visibleSections = config.sections.filter((section) => section.visible)
  const hasItemsSection = visibleSections.some((section) => section.id === 'items')
  const pages = preparePages(hasItemsSection ? model.items : [])
  const hasTotalsSection = visibleSections.some((section) => section.id === 'totals')
  const orderedCustomBlocks: OrderedCustomBlock[] = config.custom_blocks
    .map((block, originalIndex) => ({ block, originalIndex }))
    .sort((left, right) => {
      const leftOrder = left.block.order ?? Number.MAX_SAFE_INTEGER
      const rightOrder = right.block.order ?? Number.MAX_SAFE_INTEGER
      return leftOrder - rightOrder || left.originalIndex - right.originalIndex
    })

  function blocksFor(placement: PrintPresetCustomBlockPlacement) {
    return orderedCustomBlocks.filter(({ block }) => block.placement === placement)
  }

  function renderCustomBlocks(placement: PrintPresetCustomBlockPlacement) {
    const blocks = blocksFor(placement)
    if (blocks.length === 0) return null

    return blocks.map(({ block, originalIndex }) => (
      <section
        key={`${placement}-${block.id}-${originalIndex}`}
        className="qp-custom-block"
      >
        <h3>{block.title}</h3>
        <p>{block.content}</p>
      </section>
    ))
  }

  function renderHeader() {
    const headingLines: ReactNode[] = []
    if (fieldVisible(config, 'doc.number')) {
      headingLines.push(
        <Fragment key="number">
          {config.number_label}
          {model.number}
        </Fragment>,
      )
    }
    if (fieldVisible(config, 'doc.reference') && model.reference !== undefined && model.reference !== null) {
      headingLines.push(<Fragment key="reference">{model.reference}</Fragment>)
    }
    if (fieldVisible(config, 'doc.date')) {
      headingLines.push(
        <Fragment key="date">
          {fieldLabel(config, 'doc.date', 'Release date:')} {formatDate(model.date, 'long')}
        </Fragment>,
      )
    }

    return (
      <header className="qp-header">
        <div className="qp-header-content">
          <div className="qp-logo-section">
            {fieldVisible(config, 'company.logo') && model.company.logo ? (
              <div className="qp-logo-container">
                <img src={model.company.logo} alt={model.company.name} className="qp-logo" />
              </div>
            ) : null}
            <div className="qp-company-info">
              {fieldVisible(config, 'company.name') ? <h1>{model.company.name}</h1> : null}
              {fieldVisible(config, 'company.email') && model.company.email ? (
                <p>{model.company.email}</p>
              ) : null}
              {fieldVisible(config, 'company.phone') && model.company.phone ? (
                <p>{model.company.phone}</p>
              ) : null}
              {fieldVisible(config, 'company.website') && model.company.website ? (
                <p>{model.company.website}</p>
              ) : null}
            </div>
          </div>
          <div className="qp-quote-header">
            {fieldVisible(config, 'doc.title') ? <h2>{config.title}</h2> : null}
            {headingLines.length > 0 ? (
              <p>
                {headingLines.map((line, index) => (
                  <Fragment key={index}>
                    {index > 0 ? <br /> : null}
                    {line}
                  </Fragment>
                ))}
              </p>
            ) : null}
          </div>
        </div>
      </header>
    )
  }

  function renderCustomer(section: PrintPresetSection) {
    const rows: { id: string; label: string; value: string }[] = []
    if (fieldVisible(config, 'customer.name')) {
      rows.push({
        id: 'name',
        label: fieldLabel(config, 'customer.name', 'Customer:'),
        value: model.customer.name,
      })
    }
    if (fieldVisible(config, 'customer.phone')) {
      rows.push({
        id: 'phone',
        label: fieldLabel(config, 'customer.phone', 'Phone:'),
        value: model.customer.phone,
      })
    }

    return (
      <section className="qp-customer-section">
        <h3>{section.label || 'Customer:'}</h3>
        {rows.length > 0 ? (
          <table className="qp-customer-table">
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>{row.label}</td>
                  <td className="qp-font-semibold">{row.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </section>
    )
  }

  function renderItems(page: PageSlice) {
    const colSpan = Math.max(itemColumns.length, 1)
    const totals = model.totals
    const showSubtotal = page.is_last_page && hasTotalsSection && totals !== null && fieldVisible(config, 'totals.subtotal')
    const showTax =
      page.is_last_page &&
      hasTotalsSection &&
      totals !== null &&
      fieldVisible(config, 'totals.tax') &&
      totals.taxLabel !== null
    const showTotal = page.is_last_page && hasTotalsSection && totals !== null && fieldVisible(config, 'totals.total')
    const hasTotals = showSubtotal || showTax || showTotal

    return (
      <table className="qp-items-table">
        <colgroup>
          {itemColumns.map((column) => (
            <col key={column.id} style={{ width: columnWidth(column.id) }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {itemColumns.map((column) => (
              <th key={column.id} className={columnClass(column.id)}>
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {page.items.length === 0 ? (
            <tr>
              <td colSpan={colSpan} className="qp-text-center qp-text-gray-500 qp-text-sm qp-py-1">
                No items in this {config.title.toLowerCase()}
              </td>
            </tr>
          ) : (
            page.items.map(({ item, global_counter }) => (
              <tr key={item.id} className="qp-text-sm">
                {itemColumns.map((column) => (
                  <td key={column.id} className={`${columnClass(column.id)} qp-py-1`}>
                    {itemValue(column, item, global_counter)}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
        {hasTotals ? (
          <tfoot>
            {showSubtotal && totals ? (
              <tr>
                <td colSpan={Math.max(colSpan - 1, 1)} className="qp-text-right qp-font-semibold">
                  {fieldLabel(config, 'totals.subtotal', 'Subtotal:')}
                </td>
                <td className="qp-text-right qp-font-semibold">{formatMoney(totals.subtotal)}</td>
              </tr>
            ) : null}
            {showTax && totals ? (
              <tr>
                <td colSpan={Math.max(colSpan - 1, 1)} className="qp-text-right">
                  {totals.taxLabel || fieldLabel(config, 'totals.tax', 'Tax:')}
                </td>
                <td className="qp-text-right">{formatMoney(totals.taxAmount)}</td>
              </tr>
            ) : null}
            {showTotal && totals ? (
              <tr className="qp-bg-gray-100">
                <td colSpan={Math.max(colSpan - 1, 1)} className="qp-text-right qp-font-bold">
                  {fieldLabel(config, 'totals.total', 'Total:')}
                </td>
                <td className="qp-text-right qp-font-bold qp-text-lg">{formatMoney(totals.total)}</td>
              </tr>
            ) : null}
          </tfoot>
        ) : null}
      </table>
    )
  }

  function renderTotals(page: PageSlice) {
    if (hasItemsSection || !page.is_last_page || !hasTotalsSection || model.totals === null) {
      return null
    }

    const totals = model.totals
    const rows = [
      fieldVisible(config, 'totals.subtotal'),
      fieldVisible(config, 'totals.tax') && totals.taxLabel !== null,
      fieldVisible(config, 'totals.total'),
    ]
    if (!rows.some(Boolean)) return null

    return (
      <table className="qp-items-table qp-totals-table">
        <tfoot>
          {rows[0] ? (
            <tr>
              <td className="qp-text-right qp-font-semibold">
                {fieldLabel(config, 'totals.subtotal', 'Subtotal:')}
              </td>
              <td className="qp-text-right qp-font-semibold">{formatMoney(totals.subtotal)}</td>
            </tr>
          ) : null}
          {rows[1] ? (
            <tr>
              <td className="qp-text-right">
                {totals.taxLabel || fieldLabel(config, 'totals.tax', 'Tax:')}
              </td>
              <td className="qp-text-right">{formatMoney(totals.taxAmount)}</td>
            </tr>
          ) : null}
          {rows[2] ? (
            <tr className="qp-bg-gray-100">
              <td className="qp-text-right qp-font-bold">
                {fieldLabel(config, 'totals.total', 'Total:')}
              </td>
              <td className="qp-text-right qp-font-bold qp-text-lg">{formatMoney(totals.total)}</td>
            </tr>
          ) : null}
        </tfoot>
      </table>
    )
  }

  function renderPaymentStatus(page: PageSlice) {
    if (!page.is_last_page || !model.paymentStatus) return null
    return (
      <section className="qp-payment-status">
        <strong>Payment status:</strong> {model.paymentStatus}
      </section>
    )
  }

  function renderTerms(page: PageSlice) {
    if (!page.is_last_page || model.terms.length === 0) return null
    return (
      <section className="qp-terms-section">
        <h3>Terms &amp; Conditions:</h3>
        <ul className="qp-terms-list">
          {model.terms.map((term, index) => (
            <li key={index}>{term}</li>
          ))}
        </ul>
      </section>
    )
  }

  function renderSignature(page: PageSlice) {
    if (!page.is_last_page) return null
    return (
      <section className="qp-signature-section">
        <div>Received by</div>
        <div>Signature</div>
        <div>Date</div>
      </section>
    )
  }

  function renderFooter(page: PageSlice) {
    return (
      <footer className="qp-footer">
        {fieldVisible(config, 'company.tax_code') && model.company.taxCode ? (
          <div className="qp-footer-content">
            {fieldLabel(config, 'company.tax_code', 'Tax Registration:')} {model.company.taxCode}
          </div>
        ) : null}
        {fieldVisible(config, 'company.commercial_registration') && model.company.commercialReg ? (
          <div className="qp-footer-content">
            {fieldLabel(config, 'company.commercial_registration', 'Commercial Registration:')} {model.company.commercialReg}
          </div>
        ) : null}
        <hr />
        <div className="qp-page-number">
          Page {page.page_number} of {page.total_pages}
        </div>
      </footer>
    )
  }

  function renderSection(section: PrintPresetSection, page: PageSlice): ReactNode {
    switch (section.id) {
      case 'header':
        return renderHeader()
      case 'customer':
        return renderCustomer(section)
      case 'items':
        return renderItems(page)
      case 'totals':
        return renderTotals(page)
      case 'payment_status':
        return renderPaymentStatus(page)
      case 'terms':
        return renderTerms(page)
      case 'signature':
        return renderSignature(page)
      case 'footer':
        return renderFooter(page)
      default:
        return null
    }
  }

  function renderSectionWithAnchors(section: PrintPresetSection, page: PageSlice) {
    const content = renderSection(section, page)
    if (section.id === 'terms') {
      return (
        <Fragment key={section.id}>
          {page.is_last_page ? renderCustomBlocks('terms_before') : null}
          {content}
          {page.is_last_page ? renderCustomBlocks('terms_after') : null}
        </Fragment>
      )
    }

    const placement: PrintPresetCustomBlockPlacement | null =
      section.id === 'header'
        ? 'header_after'
        : section.id === 'customer'
          ? 'customer_after'
          : section.id === 'items'
            ? 'items_after'
            : section.id === 'totals'
              ? 'totals_after'
              : null
    const after =
      placement === 'header_after' || placement === 'customer_after'
        ? renderCustomBlocks(placement)
        : page.is_last_page && placement
          ? renderCustomBlocks(placement)
          : null

    return (
      <Fragment key={section.id}>
        {content}
        {after}
      </Fragment>
    )
  }

  function renderPageSections(page: PageSlice) {
    const nodes: ReactNode[] = []
    let contentNodes: ReactNode[] = []

    visibleSections.forEach((section) => {
      const node = renderSectionWithAnchors(section, page)
      if (section.id === 'footer') {
        if (contentNodes.length > 0) {
          nodes.push(<div key={`content-${nodes.length}`}>{contentNodes}</div>)
          contentNodes = []
        }
        nodes.push(node)
      } else {
        contentNodes.push(node)
      }
    })

    if (contentNodes.length > 0) {
      nodes.push(<div key={`content-${nodes.length}`}>{contentNodes}</div>)
    }
    return nodes
  }

  return (
    <>
      {pages.map((page) => (
        <div key={page.page_number} className="qp-page">
          {renderPageSections(page)}
        </div>
      ))}
    </>
  )
}
