import { View } from '../../../../components/pdf/pdf-primitives'
import { PdfSignatureBlock } from '../../../../components/pdf/signature'
import { sectionLabel, type SectionProps } from '../config'
import { SectionHeading } from '../parts'

export function SignatureSection({ config, model, design }: SectionProps) {
  const signers = config.signature_labels.slice(0, 4).map((label, index) => ({
    label,
    name: index === config.receiver_line ? model.receivedBy : '',
  }))
  if (!signers.length) return null
  return (
    <View style={{ breakInside: 'avoid' }}>
      <SectionHeading
        text={sectionLabel(config, 'signature')}
        color={design.accentText}
        size={design.text.heading}
      />
      <PdfSignatureBlock signers={signers} />
    </View>
  )
}
