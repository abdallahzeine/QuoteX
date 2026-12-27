import type { CSSProperties, ReactNode } from 'react'

export type Style = Record<string, unknown>
type StyleInput = Style | Style[] | false | null | undefined

/**
 * pdfcn's shared component tokens follow the PDF convention of using points.
 * Takumi follows browser CSS instead, where numeric lengths are pixels at
 * 96 DPI. Converting at the primitive boundary keeps the public component API
 * and the generated document's physical measurements aligned with pdfcn.
 */
const PDF_POINT_TO_CSS_PIXEL = 96 / 72

export const pointToCssPixel = (value: number): number =>
  value * PDF_POINT_TO_CSS_PIXEL

const POINT_LENGTH_PROPERTIES = new Set([
  'blockSize',
  'borderBlockEndWidth',
  'borderBlockStartWidth',
  'borderBlockWidth',
  'borderBottomLeftRadius',
  'borderBottomRightRadius',
  'borderBottomWidth',
  'borderEndEndRadius',
  'borderEndStartRadius',
  'borderInlineEndWidth',
  'borderInlineStartWidth',
  'borderInlineWidth',
  'borderLeftWidth',
  'borderRadius',
  'borderRightWidth',
  'borderStartEndRadius',
  'borderStartStartRadius',
  'borderTopLeftRadius',
  'borderTopRightRadius',
  'borderTopWidth',
  'borderWidth',
  'bottom',
  'columnGap',
  'flexBasis',
  'fontSize',
  'gap',
  'height',
  'inlineSize',
  'inset',
  'insetBlock',
  'insetBlockEnd',
  'insetBlockStart',
  'insetInline',
  'insetInlineEnd',
  'insetInlineStart',
  'left',
  'letterSpacing',
  'margin',
  'marginBlock',
  'marginBlockEnd',
  'marginBlockStart',
  'marginBottom',
  'marginInline',
  'marginInlineEnd',
  'marginInlineStart',
  'marginLeft',
  'marginRight',
  'marginTop',
  'maxBlockSize',
  'maxHeight',
  'maxInlineSize',
  'maxWidth',
  'minBlockSize',
  'minHeight',
  'minInlineSize',
  'minWidth',
  'outlineOffset',
  'outlineWidth',
  'padding',
  'paddingBlock',
  'paddingBlockEnd',
  'paddingBlockStart',
  'paddingBottom',
  'paddingInline',
  'paddingInlineEnd',
  'paddingInlineStart',
  'paddingLeft',
  'paddingRight',
  'paddingTop',
  'right',
  'rowGap',
  'textDecorationThickness',
  'textIndent',
  'top',
  'width',
])

function normalizeTakumiStyle(style: Style): Style {
  const { paddingHorizontal, paddingVertical, ...normalized } = style

  if (paddingHorizontal !== undefined) {
    normalized.paddingLeft ??= paddingHorizontal
    normalized.paddingRight ??= paddingHorizontal
  }
  if (paddingVertical !== undefined) {
    normalized.paddingBottom ??= paddingVertical
    normalized.paddingTop ??= paddingVertical
  }

  if (normalized.borderWidth !== undefined) normalized.borderStyle ??= 'solid'
  for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
    if (normalized[`border${side}Width`] !== undefined) normalized[`border${side}Style`] ??= 'solid'
  }

  return Object.fromEntries(
    Object.entries(normalized).map(([property, value]) => [
      property,
      typeof value === 'number' && POINT_LENGTH_PROPERTIES.has(property)
        ? pointToCssPixel(value)
        : value,
    ]),
  )
}

/** Merges a style list and converts its point lengths to CSS px. */
export function flatten(style?: StyleInput): Style | undefined {
  if (!style) return undefined
  return normalizeTakumiStyle(
    Array.isArray(style) ? Object.assign({}, ...style.filter(Boolean)) : style,
  )
}

type ViewProps = {
  children?: ReactNode
  style?: StyleInput
}

export function View({ children, style }: ViewProps) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', ...flatten(style) } as CSSProperties}>
      {children}
    </div>
  )
}

/** Text whose direction comes from its own content, so Arabic reads right to left. */
export function Text({ children, style }: ViewProps) {
  return (
    <span dir="auto" style={flatten(style) as CSSProperties}>
      {children}
    </span>
  )
}

export function Image({ src, style }: { src: string; style?: StyleInput }) {
  return <img src={src} style={flatten(style) as CSSProperties} alt="" />
}
