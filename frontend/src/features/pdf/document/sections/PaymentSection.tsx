import { Badge } from '../../../../components/pdf/badge'
import { View } from '../../../../components/pdf/pdf-primitives'
import { labelOf, sectionLabel, valueOf, type SectionProps } from '../config'
import { formatDate } from '../format'
import { MetaList, SectionHeading, labelColumn, type MetaRow } from '../parts'

export function PaymentSection({ config, model, design }: SectionProps) {
  const { payment } = model
  if (!payment) return null
  const paid = payment.status === 'paid'
  const rows: MetaRow[] = [
    { label: labelOf(config, 'payment.method'), value: valueOf(config, 'payment.method', payment.method) },
    {
      label: labelOf(config, 'payment.reference'),
      value: valueOf(config, 'payment.reference', payment.reference),
    },
    {
      label: labelOf(config, 'payment.paid_date'),
      value: valueOf(config, 'payment.paid_date', formatDate(payment.paidAt)),
    },
  ].filter((row) => row.value)

  const width = design.contentWidth * 0.62
  return (
    <View style={{ width, breakInside: 'avoid', rowGap: 6 }}>
      <SectionHeading
        text={sectionLabel(config, 'payment_status') || 'Payment status'}
        color={design.accentText}
        size={design.text.heading}
      />
      <Badge label={paid ? 'PAID' : 'UNPAID'} variant={paid ? 'success' : 'warning'} />
      {rows.length ? (
        <MetaList rows={rows} labelWidth={labelColumn(rows, design.text.body, width * 0.45)} />
      ) : null}
    </View>
  )
}
