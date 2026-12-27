import type { TemplateItemColumn } from '../../../../api/printTemplates'
import { View } from '../../../../components/pdf/pdf-primitives'
import { Table, TableBody, TableCell, TableHeader, TableRow } from '../../../../components/pdf/table'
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

export function ItemsSection({ config, model, design }: SectionProps) {
  const columns = config.item_columns.filter((column) => column.visible)
  const heading = sectionLabel(config, 'items')
  if (!columns.length) return null

  const headers = columns.map((column) => headerText(column, config.currency.trim()))
  const rows = model.items.map((item, index) =>
    columns.map((column) => cellText(column.id, item, index)),
  )
  // Many columns leave less room for the space between them.
  const padding = columns.length > 6 ? { ...design.cell, x: Math.min(design.cell.x, 4) } : design.cell
  const widths = columnWidths(
    columns.map((column) => column.id),
    headers,
    rows,
    { width: design.contentWidth, fontSize: design.text.body, padding: padding.x },
  )

  return (
    <View>
      <SectionHeading text={heading} color={design.accentText} size={design.text.heading} />
      <Table variant={config.style.table_style} padding={padding} fontSize={design.text.body}>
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
              <TableRow key={model.items[rowIndex].id}>
                {cells.map((value, index) => (
                  <TableCell
                    key={columns[index].id}
                    align={RIGHT.has(columns[index].id) ? 'right' : 'left'}
                    style={RIGHT.has(columns[index].id) ? { whiteSpace: 'nowrap' } : undefined}
                  >
                    {value || '\u00a0'}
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
