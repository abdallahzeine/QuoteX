// The footer and the running header. They are separate trees from the body.
import { PageNumber } from '../../../components/pdf/page-number'
import { Text, View } from '../../../components/pdf/pdf-primitives'
import {
  labelOf,
  sectionLabel,
  sectionShown,
  shows,
  valueOf,
  type SectionProps,
} from './config'
import { WRAP } from './parts'

/** The running header is one line; what does not fit ends in an ellipsis. */
const ONE_LINE = {
  whiteSpace: 'nowrap',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  minWidth: 0,
}

function bandStyle({ design }: SectionProps) {
  return {
    width: '100%',
    paddingLeft: design.margin.left,
    paddingRight: design.margin.right,
    fontFamily: design.theme.typography.body.fontFamily,
    fontSize: design.text.small - 0.5,
    lineHeight: 1.35,
    color: design.theme.colors.mutedForeground,
  }
}

function footerParts({ config }: SectionProps) {
  if (!sectionShown(config, 'footer')) return null
  const parts = {
    label: sectionLabel(config, 'footer'),
    text: config.footer_text.trim(),
    pages: shows(config, 'doc.page_number'),
  }
  return parts.label || parts.text || parts.pages ? parts : null
}

export const hasFooter = (props: SectionProps) => footerParts(props) !== null

export function FooterBand(props: SectionProps) {
  const parts = footerParts(props)
  if (!parts) return null
  const { config, design } = props
  const word = labelOf(config, 'doc.page_number') || 'Page'
  return (
    <View style={{ ...bandStyle(props), paddingBottom: 18 }}>
      <View
        style={{
          flexDirection: 'row',
          justifyContent: 'space-between',
          alignItems: 'flex-end',
          columnGap: 16,
          borderTopWidth: 0.6,
          borderColor: design.theme.colors.border,
          paddingTop: 6,
        }}
      >
        <View style={{ flexGrow: 1, flexBasis: 0, minWidth: 0, rowGap: 1 }}>
          {[parts.label, parts.text].filter(Boolean).map((line, index) => (
            <Text key={index} style={{ ...WRAP, textAlign: 'left' }}>
              {line}
            </Text>
          ))}
        </View>
        {parts.pages ? <PageNumber format={`${word} {page} of {total}`} /> : null}
      </View>
    </View>
  )
}

function headerParts({ config, model }: SectionProps) {
  if (!config.style.running_header) return null
  const parts = {
    company: valueOf(config, 'company.name', model.company.name),
    title: valueOf(config, 'doc.title', config.title),
    number: valueOf(config, 'doc.number', model.number),
  }
  return parts.company || parts.title || parts.number ? parts : null
}

export const hasRunningHeader = (props: SectionProps) => headerParts(props) !== null

export function RunningHeaderBand(props: SectionProps) {
  const parts = headerParts(props)
  if (!parts) return null
  const { design } = props
  return (
    <View style={{ ...bandStyle(props), paddingTop: 16 }}>
      <View
        style={{
          flexDirection: 'row',
          justifyContent: 'space-between',
          columnGap: 16,
          borderBottomWidth: 0.6,
          borderColor: design.theme.colors.border,
          paddingBottom: 5,
        }}
      >
        <Text style={{ ...ONE_LINE, flexGrow: 1, flexBasis: 0, textAlign: 'left' }}>
          {parts.company || '\u00a0'}
        </Text>
        <View style={{ flexDirection: 'row', columnGap: 4, maxWidth: '62%' }}>
          {parts.title ? (
            <Text style={{ ...ONE_LINE, color: design.theme.colors.foreground, fontWeight: 600 }}>
              {parts.title}
            </Text>
          ) : null}
          {parts.number ? (
            <Text style={{ flexShrink: 0, color: design.theme.colors.foreground }}>{parts.number}</Text>
          ) : null}
        </View>
      </View>
    </View>
  )
}
