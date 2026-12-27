import type { Style } from './pdf-primitives'
import type { TableContext, TableVariant } from './table.types'
import type { PdfcnTheme } from './types'

const HAIRLINE = 0.6
const RULE = 1.2

const border = (side: 'Top' | 'Right' | 'Bottom' | 'Left', width: number, color: string): Style => ({
  [`border${side}Width`]: width,
  [`border${side}Color`]: color,
  [`border${side}Style`]: 'solid',
})

/** Styles whose outer cells have no fill or side rule, so their text sits on the page margin. */
export const isFlushVariant = (variant: TableVariant) => variant === 'line' || variant === 'minimal'

/** Borders, fills and text of one cell. Sizes are in points. */
export function createCellStyle(t: PdfcnTheme, cell: TableContext): Style {
  const c = t.colors
  const style: Style = {
    paddingTop: cell.padding.y,
    paddingBottom: cell.padding.y,
    paddingLeft: cell.first && isFlushVariant(cell.variant) ? 0 : cell.padding.x,
    paddingRight: cell.last && isFlushVariant(cell.variant) ? 0 : cell.padding.x,
    verticalAlign: 'top',
    fontSize: cell.header ? cell.fontSize - 0.75 : cell.fontSize,
    lineHeight: 1.35,
    color: c.foreground,
    fontWeight: cell.header ? 600 : 400,
  }
  if (cell.header) style.verticalAlign = 'bottom'

  switch (cell.variant) {
    case 'line':
      Object.assign(style, border('Bottom', cell.header ? RULE : HAIRLINE, cell.header ? c.foreground : c.border))
      break
    case 'grid':
      Object.assign(
        style,
        border('Top', HAIRLINE, c.border),
        border('Right', HAIRLINE, c.border),
        border('Bottom', HAIRLINE, c.border),
        border('Left', HAIRLINE, c.border),
        cell.header ? { backgroundColor: c.muted } : {},
      )
      break
    case 'minimal':
      if (cell.header) {
        style.color = c.mutedForeground
        Object.assign(style, border('Bottom', HAIRLINE, c.border))
      }
      break
    case 'striped':
      if (cell.header) Object.assign(style, border('Bottom', RULE, c.foreground))
      break
    case 'bordered':
      Object.assign(style, border('Bottom', HAIRLINE, c.border))
      if (cell.header) {
        Object.assign(style, border('Top', RULE, c.foreground), border('Bottom', RULE, c.foreground), {
          backgroundColor: c.muted,
        })
      }
      Object.assign(
        style,
        cell.first ? border('Left', RULE, c.foreground) : border('Left', HAIRLINE, c.border),
        cell.last ? border('Right', RULE, c.foreground) : {},
      )
      break
    case 'primary-header':
      Object.assign(style, border('Bottom', HAIRLINE, c.border))
      if (cell.header) {
        Object.assign(style, {
          backgroundColor: c.primary,
          color: c.primaryForeground,
          borderBottomColor: c.primary,
        })
      }
      break
  }
  return style
}
