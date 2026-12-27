import { Image, Text, View } from '../../../../components/pdf/pdf-primitives'
import {
  documentNumberLabel,
  labelOf,
  sectionLabel,
  shows,
  valueOf,
  type PdfLogo,
  type SectionProps,
} from '../config'
import { formatDate, formatDateAfter } from '../format'
import { Line, MetaList, SectionHeading, WRAP, labelColumn, type Align, type MetaRow } from '../parts'

type Props = SectionProps & { logo: PdfLogo | null }

/** The logo at its own shape, as large as its size setting allows. */
function logoSize(logo: PdfLogo, box: { width: number; height: number }) {
  const scale = Math.min(box.width / logo.width, box.height / logo.height)
  return { width: logo.width * scale, height: logo.height * scale }
}

function sellerLines({ config, model }: SectionProps) {
  const { company } = model
  const line = (id: Parameters<typeof valueOf>[1], value: string) => ({
    label: labelOf(config, id),
    value: valueOf(config, id, value),
  })
  const filled = (lines: { label: string; value: string }[]) => lines.filter((l) => l.value)
  return {
    name: valueOf(config, 'company.name', company.name),
    nameLabel: labelOf(config, 'company.name'),
    address: filled(
      company.address.split('\n').map((value) => line('company.address', value)),
    ).map((l, index) => (index ? { ...l, label: '' } : l)),
    contacts: filled([
      line('company.phone', company.phone),
      line('company.email', company.email),
      line('company.website', company.website),
    ]),
    legal: filled([
      line('company.tax_code', company.taxCode),
      line('company.commercial_registration', company.commercialRegistration),
    ]),
  }
}

function metaRows({ config, model }: SectionProps): MetaRow[] {
  const due =
    model.date && config.due_days !== null ? formatDateAfter(model.date, config.due_days) : ''
  return [
    {
      label: documentNumberLabel(config),
      value: valueOf(config, 'doc.number', model.number),
      strong: true,
    },
    { label: labelOf(config, 'doc.date'), value: valueOf(config, 'doc.date', formatDate(model.date)) },
    { label: labelOf(config, 'doc.due_date'), value: valueOf(config, 'doc.due_date', due) },
    {
      label: labelOf(config, 'doc.reference'),
      value: valueOf(config, 'doc.reference', model.references.join('\n')),
    },
  ].filter((row) => row.value)
}

function Seller({ align, logo, ...props }: Props & { align: Align }) {
  const { config, design } = props
  const { theme, text } = design
  const seller = sellerLines(props)
  const muted = { fontSize: text.small, color: theme.colors.mutedForeground }
  const alignItems = { left: 'flex-start', center: 'center', right: 'flex-end' }[align]
  const image = logo && shows(config, 'company.logo') ? logo : null

  return (
    <View style={{ rowGap: 2, minWidth: 0 }}>
      <SectionHeading
        text={sectionLabel(config, 'header')}
        color={design.accentText}
        size={text.heading}
        align={align}
      />
      {image ? (
        <View style={{ alignItems, marginBottom: 8, rowGap: 3 }}>
          <Image src={image.src} style={logoSize(image, design.logoBox)} />
          {labelOf(config, 'company.logo') ? (
            <Text style={{ ...muted, textAlign: align }}>{labelOf(config, 'company.logo')}</Text>
          ) : null}
        </View>
      ) : null}
      {seller.name ? (
        <Line
          label={seller.nameLabel}
          value={seller.name}
          align={align}
          style={{
            fontFamily: theme.typography.heading.fontFamily,
            fontSize: text.name,
            fontWeight: 700,
            lineHeight: 1.3,
            marginBottom: 2,
          }}
        />
      ) : null}
      {[seller.address, seller.contacts, seller.legal].map((group, index) =>
        !group.length ? null : align === 'center' ? (
          <View
            key={index}
            style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', columnGap: 12, ...muted }}
          >
            {group.map((line, at) => (
              <Line key={at} label={line.label} value={line.value} />
            ))}
          </View>
        ) : (
          <View key={index} style={{ marginTop: index ? 3 : 0, ...muted }}>
            {group.map((line, at) => (
              <Line key={at} label={line.label} value={line.value} align={align} />
            ))}
          </View>
        ),
      )}
    </View>
  )
}

function Title({ align, ...props }: SectionProps & { align: Align }) {
  const { config, design } = props
  const title = valueOf(config, 'doc.title', config.title)
  if (!title) return null
  const { theme, text } = design
  const eyebrow = labelOf(config, 'doc.title')
  return (
    <View>
      {eyebrow ? (
        <Text style={{ fontSize: text.small, color: theme.colors.mutedForeground, textAlign: align }}>
          {eyebrow}
        </Text>
      ) : null}
      <Text
        style={{
          ...WRAP,
          fontFamily: theme.typography.heading.fontFamily,
          fontSize: text.title,
          fontWeight: 700,
          lineHeight: 1.25,
          color: design.accentText,
          textAlign: align,
        }}
      >
        {title}
      </Text>
    </View>
  )
}

const Rule = ({ color }: { color: string }) => (
  <View style={{ height: 1.6, backgroundColor: color }} />
)

export function HeaderSection(props: Props) {
  const { config, design } = props
  const { theme, text, space } = design
  const rows = metaRows(props)
  const layout = config.style.header_layout
  const gap = Math.max(10, space.block + 4)

  if (layout === 'centered') {
    return (
      <View style={{ rowGap: gap, breakInside: 'avoid' }}>
        <Seller {...props} align="center" />
        <Rule color={design.accent} />
        <View style={{ rowGap: 8 }}>
          <Title {...props} align="center" />
          {rows.length ? (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', columnGap: 28, rowGap: 8 }}>
              {rows.map((row, index) => (
                <View key={index} style={{ alignItems: 'center', rowGap: 1, maxWidth: design.contentWidth * 0.45 }}>
                  {row.label ? (
                    <Text style={{ fontSize: text.small, color: theme.colors.mutedForeground }}>
                      {row.label}
                    </Text>
                  ) : null}
                  <Text style={{ ...WRAP, whiteSpace: 'pre-line', fontWeight: row.strong ? 700 : 600, textAlign: 'center' }}>
                    {row.value}
                  </Text>
                </View>
              ))}
            </View>
          ) : null}
        </View>
      </View>
    )
  }

  const reversed = layout === 'logo-right'
  const titleWidth = design.contentWidth * 0.42
  const meta = (
    <View key="title" style={{ width: titleWidth, flexShrink: 0, rowGap: 8 }}>
      <Title {...props} align={reversed ? 'left' : 'right'} />
      <MetaList
        rows={rows}
        labelWidth={labelColumn(rows, text.body, titleWidth * 0.5)}
        valueAlign={reversed ? 'left' : 'right'}
      />
    </View>
  )
  const seller = (
    <View key="seller" style={{ flexGrow: 1, flexBasis: 0, minWidth: 0 }}>
      <Seller {...props} align={reversed ? 'right' : 'left'} />
    </View>
  )

  return (
    <View style={{ rowGap: gap, breakInside: 'avoid' }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-start', columnGap: space.column }}>
        {reversed ? [meta, seller] : [seller, meta]}
      </View>
      <Rule color={design.accent} />
    </View>
  )
}
