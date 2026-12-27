import type { TemplateBlock, TemplateBlockPlacement } from '../../../../api/printTemplates'
import { KeepTogether } from '../../../../components/pdf/keep-together'
import { Text } from '../../../../components/pdf/pdf-primitives'
import type { SectionProps } from '../config'
import { SectionHeading, WRAP } from '../parts'

export function blocksAt(blocks: TemplateBlock[], placement: TemplateBlockPlacement) {
  return blocks
    .filter((block) => block.placement === placement && (block.title.trim() || block.content.trim()))
    .sort((a, b) => (a.order ?? Number.MAX_SAFE_INTEGER) - (b.order ?? Number.MAX_SAFE_INTEGER))
}

export function TextBlock({ block, design }: { block: TemplateBlock } & Pick<SectionProps, 'design'>) {
  return (
    <KeepTogether>
      <SectionHeading text={block.title.trim()} color={design.accentText} size={design.text.heading} />
      {block.content
        .trim()
        .split('\n')
        .map((line, index) => (
          <Text key={index} style={{ ...WRAP, textAlign: 'left' }}>
            {line.trim() || '\u00a0'}
          </Text>
        ))}
    </KeepTogether>
  )
}
