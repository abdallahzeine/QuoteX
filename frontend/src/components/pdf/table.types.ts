import type { ReactNode } from 'react'
import type { Style } from './pdf-primitives'

export type TableVariant = 'line' | 'grid' | 'minimal' | 'striped' | 'bordered' | 'primary-header'

type CellAlign = 'left' | 'center' | 'right'

/** Cell padding in points. */
export type CellPadding = { x: number; y: number }

export type TableProps = {
  children?: ReactNode
  variant: TableVariant
  padding: CellPadding
  fontSize: number
}

export type TableSectionProps = { children?: ReactNode }

export type TableRowProps = {
  children?: ReactNode
  header?: boolean
  stripe?: boolean
  /** The row may continue on the next page. */
  splittable?: boolean
}

export type TableCellProps = {
  children?: ReactNode
  align?: CellAlign
  /** A CSS width, for example "15%". Only the header row needs it. */
  width?: string
  colSpan?: number
  style?: Style
  /** Set by Table and TableRow. */
  table?: TableContext
}

export type TableContext = {
  variant: TableVariant
  padding: CellPadding
  fontSize: number
  header: boolean
  first: boolean
  last: boolean
}
