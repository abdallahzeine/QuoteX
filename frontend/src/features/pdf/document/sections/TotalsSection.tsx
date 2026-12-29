import { Text, View } from '../../../../components/pdf/pdf-primitives'
import { isFlushVariant } from '../../../../components/pdf/table.styles'
import { labelOf, sectionLabel, shows, type SectionProps } from '../config'
import { formatMoney } from '../format'
import { SectionHeading, WRAP } from '../parts'

/** "Tax (VAT 15%)", or the model's own wording when it starts with the label. */
function labelled(label: string, detail: string | null) {
  if (!detail) return label
  if (!label) return detail
  return detail.toLowerCase().startsWith(label.toLowerCase()) ? detail : `${label} (${detail})`
}

export function TotalsSection({ config, model, design }: SectionProps) {
  const { totals } = model
  if (!totals) return null
  const { theme, text, cell } = design
  const currency = config.currency?.trim() ?? ''
  const money = (value: string) =>
    currency ? `${currency} ${formatMoney(value)}` : formatMoney(value)

  const discount = shows(config, 'totals.discount') ? totals.discount : null
  // With the discount line switched off, the subtotal is the one after it, so
  // that the printed numbers still add up.
  const subtotal = discount ? totals.subtotal : (totals.discount?.netSubtotal ?? totals.subtotal)

  const rows = [
    shows(config, 'totals.subtotal') && {
      label: labelOf(config, 'totals.subtotal'),
      value: money(subtotal),
    },
    discount && {
      label: labelled(labelOf(config, 'totals.discount'), discount.detail),
      value: `-${money(discount.amount)}`,
    },
    shows(config, 'totals.tax') &&
      totals.taxLabel !== null && {
        label: labelled(labelOf(config, 'totals.tax'), totals.taxLabel),
        value: money(totals.taxAmount),
      },
  ].filter((row) => !!row)
  const total = shows(config, 'totals.total')
  const heading = sectionLabel(config, 'totals')
  if (!rows.length && !total) return null

  const line = {
    flexDirection: 'row' as const,
    justifyContent: 'space-between' as const,
    alignItems: 'baseline' as const,
    columnGap: 12,
    paddingHorizontal: isFlushVariant(config.style.table_style) ? 0 : cell.x,
  }
  return (
    <View style={{ alignItems: 'flex-end', breakInside: 'avoid' }}>
      <View style={{ minWidth: design.contentWidth * 0.44, maxWidth: design.contentWidth }}>
        <SectionHeading
          text={heading}
          color={design.accentText}
          size={text.heading}
        />
        {rows.map((row, index) => (
          <View key={index} style={{ ...line, paddingVertical: cell.y * 0.6 }}>
            <Text style={{ ...WRAP, color: theme.colors.mutedForeground }}>{row.label}</Text>
            <Text style={{ flexShrink: 0, whiteSpace: 'nowrap', textAlign: 'right' }}>
              {row.value}
            </Text>
          </View>
        ))}
        {total ? (
          <View
            style={{
              ...line,
              marginTop: 3,
              paddingVertical: cell.y + 1,
              borderTopWidth: 1.6,
              borderColor: design.accentText,
            }}
          >
            <Text style={{ ...WRAP, fontSize: text.body + 1, fontWeight: 700 }}>
              {labelOf(config, 'totals.total')}
            </Text>
            <Text
              style={{
                flexShrink: 0,
                whiteSpace: 'nowrap',
                textAlign: 'right',
                fontSize: text.total,
                fontWeight: 700,
                color: design.accentText,
              }}
            >
              {money(totals.total)}
            </Text>
          </View>
        ) : null}
      </View>
    </View>
  )
}
