import type { TemplateItemColumn } from '../../../../api/printTemplates'
import { View } from '../../../../components/pdf/pdf-primitives'
import { Table, TableBody, TableCell, TableHeader, TableRow } from '../../../../components/pdf/table'
import { productDescription } from '../../../../shared/productDescription'
import type { PdfDocumentItem } from '../../types'
import { sectionLabel, type SectionProps } from '../config'
import { formatMoney, formatQuantity } from '../format'
import { SectionHeading } from '../parts'
import { columnWidths } from './columnWidths'

const RIGHT = new Set(['quantity', 'unit_price', 'total_price'])
const PRICES = new Set(['unit_price', 'total_price'])

function cellText(id: string, item: PdfDocumentItem, index: number): string {
  switch (id) {
    case 'index':
      return String(index + 1)
    case 'name':
      return item.name
    case 'description':
      return productDescription(item.name, item.description) || '–'
    case 'model_number':
      return item.modelNumber || '–'
    case 'manufacturer':
      return item.manufacturer || '–'
    case 'quantity':
      return formatQuantity(item.quantity)
    case 'unit_price':
      return item.unitPrice === undefined ? '–' : formatMoney(item.unitPrice)
    case 'total_price':
      return item.totalPrice === undefined ? '–' : formatMoney(item.totalPrice)
    default:
      // A custom column is filled in by hand.
      return ''
  }
}

/** The column's label, with the currency beside it for money. */
function headerText(column: TemplateItemColumn, currency: string) {
  const { label } = column
  if (!currency || !PRICES.has(column.id) || label.includes(currency)) return label
  return label ? `${label}\n(${currency})` : `(${currency})`
}

/** Keeps the typed line breaks; each line takes its own text direction. */
function Lines({ text }: { text: string }) {
  return text.split(/\r?\n/).map((line, index) => (
    <div key={index} dir="auto">
      {line.trim() || '\u00a0'}
    </div>
  ))
}

/**
 * A row this tall may continue on the next page. Held together it would leave
 * most of a page empty.
 */
const isTall = ({ description }: PdfDocumentItem) =>
  description.length > 300 || description.split('\n').length > 10

export function ItemsSection({ config, model, design }: SectionProps) {
  const columns = config.item_columns.filter((column) => column.visible)
  const heading = sectionLabel(config, 'items')
  if (!columns.length) return null

  const currency = config.currency?.trim() ?? ''
  const headers = columns.map((column) => headerText(column, currency))
  const rows = model.items.map((item, index) =>
    columns.map((column) => cellText(column.id, item, index)),
  )
  // Many columns leave less room for the text and the space between them.
  const crowded = columns.length > 7
  const padding =
    columns.length > 6 ? { ...design.cell, x: Math.min(design.cell.x, crowded ? 3 : 4) } : design.cell
  const fontSize = crowded ? Math.min(design.text.body - 1, 8.75) : design.text.body
  const widths = columnWidths(
    columns.map((column) => column.id),
    headers,
    rows,
    { width: design.contentWidth, fontSize, padding: padding.x },
  )

  return (
    <View>
      <SectionHeading text={heading} color={design.accentText} size={design.text.heading} />
      <Table variant={config.style.table_style} padding={padding} fontSize={fontSize}>
        <TableHeader>
          <TableRow header>
            {columns.map((column, index) => (
              <TableCell
                key={column.id}
                align={RIGHT.has(column.id) ? 'right' : 'left'}
                width={widths[index]}
              >
                <span style={{ whiteSpace: 'pre-line' }}>{headers[index]}</span>
              </TableCell>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.length ? (
            rows.map((cells, rowIndex) => (
              <TableRow key={model.items[rowIndex].id} splittable={isTall(model.items[rowIndex])}>
                {cells.map((value, index) => (
                  <TableCell
                    key={columns[index].id}
                    align={RIGHT.has(columns[index].id) ? 'right' : 'left'}
                    style={RIGHT.has(columns[index].id) ? { whiteSpace: 'nowrap' } : undefined}
                  >
                    {columns[index].id === 'description' ? (
                      <Lines text={value} />
                    ) : (
                      value || '\u00a0'
                    )}
                  </TableCell>
                ))}
              </TableRow>
            ))
          ) : (
            <TableRow>
              <TableCell colSpan={columns.length} align="center">
                No items
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </View>
  )
}
