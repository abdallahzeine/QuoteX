import { Text, View } from '../../../../components/pdf/pdf-primitives'
import { sectionLabel, type SectionProps } from '../config'
import { SectionHeading, WRAP } from '../parts'

/** The company's terms, then the template's. */
function termsLines({ config, model }: Pick<SectionProps, 'config' | 'model'>): string[] {
  const days = config.due_days
  const own = config.terms_text
    .split('\n')
    .filter((line) => days !== null || !line.includes('{days}'))
    .map((line) => line.replaceAll('{days}', String(days)))
  return [...model.companyTerms.split('\n'), ...own].map((line) => line.trim()).filter(Boolean)
}

export function TermsSection(props: SectionProps) {
  const { config, design } = props
  const lines = termsLines(props)
  if (!lines.length) return null
  return (
    <View style={{ breakInside: 'avoid' }}>
      <SectionHeading
        text={sectionLabel(config, 'terms') || 'Terms and conditions'}
        color={design.accentText}
        size={design.text.heading}
      />
      <View style={{ rowGap: 2 }}>
        {lines.map((line, index) => (
          <Text key={index} style={{ ...WRAP, fontSize: design.text.small, textAlign: 'left' }}>
            {line}
          </Text>
        ))}
      </View>
    </View>
  )
}
