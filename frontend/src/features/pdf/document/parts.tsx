// Small pieces shared by the sections. Sizes are in points.
import { View, Text, type Style } from '../../../components/pdf/pdf-primitives'
import { usePdfcnTheme } from '../../../components/pdf/theme-provider'

export type Align = 'left' | 'center' | 'right'

export type MetaRow = { label: string; value: string; strong?: boolean; size?: number }

/** Wraps long names and references instead of letting them leave their box. */
export const WRAP: Style = { overflowWrap: 'anywhere', minWidth: 0 }

/** The small capital heading above a part of the page. */
export function SectionHeading({
  text,
  color,
  size,
  align = 'left',
}: {
  text: string
  color: string
  size: number
  align?: Align
}) {
  if (!text) return null
  return (
    <Text
      style={{
        ...WRAP,
        color,
        fontSize: size,
        fontWeight: 700,
        textTransform: 'uppercase',
        textAlign: align,
        marginBottom: 5,
      }}
    >
      {text}
    </Text>
  )
}

/** One line: an optional muted label followed by its value. */
export function Line({
  label = '',
  value,
  align = 'left',
  style,
}: {
  label?: string
  value: string
  align?: Align
  style?: Style
}) {
  const theme = usePdfcnTheme()
  const justifyContent = { left: 'flex-start', center: 'center', right: 'flex-end' }[align]
  return (
    <View style={{ flexDirection: 'row', justifyContent, columnGap: 4, ...style }}>
      {label ? (
        <Text style={{ flexShrink: 0, color: theme.colors.mutedForeground }}>{label}</Text>
      ) : null}
      <Text style={{ ...WRAP, textAlign: align }}>{value}</Text>
    </View>
  )
}

/** The width a label column needs, in points. */
export function labelColumn(rows: MetaRow[], size: number, max: number) {
  const longest = Math.max(0, ...rows.map((row) => row.label.length))
  return longest ? Math.min(max, longest * size * 0.56 + 10) : 0
}

/** Label and value pairs with aligned columns. */
export function MetaList({
  rows,
  labelWidth,
  valueAlign = 'left',
  gap = 2.5,
}: {
  rows: MetaRow[]
  labelWidth: number
  valueAlign?: Align
  gap?: number
}) {
  const theme = usePdfcnTheme()
  return (
    <View style={{ rowGap: gap }}>
      {rows.map((row, index) => (
        <View key={index} style={{ flexDirection: 'row', columnGap: 8, alignItems: 'baseline' }}>
          {row.label ? (
            <Text
              style={{
                ...WRAP,
                width: labelWidth,
                flexShrink: 0,
                textAlign: 'left',
                color: theme.colors.mutedForeground,
              }}
            >
              {row.label}
            </Text>
          ) : null}
          <Text
            style={{
              ...WRAP,
              flexGrow: 1,
              flexBasis: 0,
              textAlign: valueAlign,
              // A value holding several references lists one per line.
              whiteSpace: 'pre-line',
              fontWeight: row.strong ? 600 : 400,
              fontSize: row.size,
            }}
          >
            {row.value}
          </Text>
        </View>
      ))}
    </View>
  )
}
