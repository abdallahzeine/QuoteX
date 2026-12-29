// pdfcn's table is built from flex boxes, whose header does not repeat across
// pages. This copy uses real table elements, so <thead> repeats and rows stay
// whole.
import { Children, cloneElement, isValidElement, type CSSProperties, type ReactElement, type ReactNode } from 'react'
import { flatten } from './pdf-primitives'
import { createCellStyle } from './table.styles'
import type {
  TableCellProps,
  TableContext,
  TableProps,
  TableRowProps,
  TableSectionProps,
} from './table.types'
import { usePdfcnTheme } from './theme-provider'

export function TableCell({ children, align = 'left', width, colSpan, style, table }: TableCellProps) {
  const theme = usePdfcnTheme()
  // Table hands this to each row, and the row to its cells.
  const context = table as TableContext
  const Tag = context.header ? 'th' : 'td'
  const css = flatten([createCellStyle(theme, context), { textAlign: align }, style ?? {}]) as CSSProperties
  return (
    <Tag colSpan={colSpan} style={{ ...css, width }}>
      <div dir="auto" style={{ textAlign: align, overflowWrap: 'anywhere' }}>
        {children}
      </div>
    </Tag>
  )
}

type RowContext = Omit<TableContext, 'header' | 'first' | 'last'>
type InjectedRow = TableRowProps & { table?: RowContext }

export function TableRow({ children, header = false, stripe = false, splittable = false, table }: InjectedRow) {
  const theme = usePdfcnTheme()
  const cells = Children.toArray(children).filter(isValidElement) as ReactElement<TableCellProps>[]
  return (
    <tr
      style={{
        breakInside: splittable ? 'auto' : 'avoid',
        backgroundColor: stripe ? theme.colors.muted : undefined,
      }}
    >
      {cells.map((cell, index) =>
        cloneElement(cell, {
          table: { ...(table as RowContext), header, first: index === 0, last: index === cells.length - 1 },
        }),
      )}
    </tr>
  )
}

export function TableHeader({ children }: TableSectionProps) {
  return <thead>{children}</thead>
}

export function TableBody({ children }: TableSectionProps) {
  return <tbody>{children}</tbody>
}

export function Table({ children, variant, padding, fontSize }: TableProps) {
  const table = { variant, padding, fontSize }
  let bodyRow = 0

  const sections = Children.map(children, (section) => {
    if (!isValidElement<TableSectionProps>(section)) return section
    const isBody = section.type === TableBody
    const rows = Children.map(section.props.children, (row: ReactNode) => {
      if (!isValidElement<InjectedRow>(row)) return row
      const stripe = isBody && variant === 'striped' && bodyRow++ % 2 === 1
      return cloneElement(row, { table, stripe })
    })
    return cloneElement(section, {}, rows)
  })

  return <table style={{ width: '100%', borderCollapse: 'collapse' }}>{sections}</table>
}
