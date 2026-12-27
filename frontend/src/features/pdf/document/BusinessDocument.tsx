import type { ReactNode } from 'react'
import type { TemplateBlockPlacement, TemplateSectionId } from '../../../api/printTemplates'
import { pointToCssPixel, View } from '../../../components/pdf/pdf-primitives'
import { PdfWatermark } from '../../../components/pdf/watermark'
import type { PdfLogo, SectionProps } from './config'
import { CustomerSection } from './sections/CustomerSection'
import { HeaderSection } from './sections/HeaderSection'
import { ItemsSection } from './sections/ItemsSection'
import { PaymentSection } from './sections/PaymentSection'
import { SignatureSection } from './sections/SignatureSection'
import { TermsSection } from './sections/TermsSection'
import { TextBlock, blocksAt } from './sections/TextBlocks'
import { TotalsSection } from './sections/TotalsSection'

/** Where text blocks attach to a section. */
const BEFORE: Partial<Record<TemplateSectionId, TemplateBlockPlacement>> = { terms: 'terms_before' }
const AFTER: Partial<Record<TemplateSectionId, TemplateBlockPlacement>> = {
  header: 'header_after',
  customer: 'customer_after',
  items: 'items_after',
  totals: 'totals_after',
  terms: 'terms_after',
}

/** The body of the document. The footer and running header are page bands. */
export function BusinessDocument({ config, model, design, logo }: SectionProps & { logo: PdfLogo | null }) {
  const { theme, text, space } = design
  const props = { config, model, design }
  const content: Partial<Record<TemplateSectionId, () => ReactNode>> = {
    header: () => <HeaderSection key="header" {...props} logo={logo} />,
    customer: () => <CustomerSection key="customer" {...props} />,
    items: () => <ItemsSection key="items" {...props} />,
    totals: () => <TotalsSection key="totals" {...props} />,
    payment_status: () => <PaymentSection key="payment" {...props} />,
    terms: () => <TermsSection key="terms" {...props} />,
    signature: () => <SignatureSection key="signature" {...props} />,
  }

  const blocks = (placement: TemplateBlockPlacement | undefined) =>
    placement
      ? blocksAt(config.custom_blocks, placement).map((block, index) => (
          <TextBlock key={`${placement}-${index}`} block={block} design={design} />
        ))
      : []

  return (
    <View
      style={{
        rowGap: space.section,
        fontFamily: theme.typography.body.fontFamily,
        fontSize: text.body,
        lineHeight: 1.4,
        color: theme.colors.foreground,
      }}
    >
      {config.watermark.trim() ? (
        <PdfWatermark text={config.watermark.trim()} width={design.page.width} />
      ) : null}
      {config.sections.flatMap((section) => [
        // A hidden section still marks where its text blocks go.
        ...blocks(BEFORE[section.id]),
        section.visible ? content[section.id]?.() : null,
        ...blocks(AFTER[section.id]),
      ])}
    </View>
  )
}

/** Page margins for the engine, in CSS px. */
export const pageMargins = ({ margin }: SectionProps['design']) => ({
  top: pointToCssPixel(margin.top),
  right: pointToCssPixel(margin.right),
  bottom: pointToCssPixel(margin.bottom),
  left: pointToCssPixel(margin.left),
})
