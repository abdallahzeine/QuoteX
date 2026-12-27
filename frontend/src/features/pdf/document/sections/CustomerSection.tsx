import { View } from '../../../../components/pdf/pdf-primitives'
import { labelOf, sectionLabel, valueOf, type SectionProps } from '../config'
import { MetaList, SectionHeading, labelColumn, type MetaRow } from '../parts'

export function CustomerSection({ config, model, design }: SectionProps) {
  const rows: MetaRow[] = [
    {
      label: labelOf(config, 'customer.name'),
      value: valueOf(config, 'customer.name', model.customer.name),
      strong: true,
      size: design.text.body + 1.5,
    },
    {
      label: labelOf(config, 'customer.phone'),
      value: valueOf(config, 'customer.phone', model.customer.phone),
    },
  ].filter((row) => row.value)
  const heading = sectionLabel(config, 'customer')
  // A heading over nothing says nothing.
  if (!rows.length) return null

  const width = design.contentWidth * 0.62
  return (
    <View style={{ width, breakInside: 'avoid' }}>
      <SectionHeading text={heading} color={design.accentText} size={design.text.heading} />
      <MetaList rows={rows} labelWidth={labelColumn(rows, design.text.body, width * 0.4)} />
    </View>
  )
}
