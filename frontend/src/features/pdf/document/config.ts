import type { TemplateConfig, TemplateFieldId } from '../../../api/printTemplates'
import type { PdfDocumentModel } from '../types'
import type { Design } from './design'

/** An image already loaded for the render, with its size in pixels. */
export type PdfLogo = { src: string; width: number; height: number }

/** What every section of the document receives. */
export type SectionProps = {
  config: TemplateConfig
  model: PdfDocumentModel
  design: Design
}

export const shows = (config: TemplateConfig, id: TemplateFieldId) =>
  config.fields[id]?.visible === true

/** The label the template gives a field, or '' when the value stands alone. */
export const labelOf = (config: TemplateConfig, id: TemplateFieldId) =>
  config.fields[id]?.label?.trim() ?? ''

/** The field's value when the field is shown, '' otherwise. */
export const valueOf = (config: TemplateConfig, id: TemplateFieldId, value: string) =>
  shows(config, id) ? value.trim() : ''

export const sectionLabel = (config: TemplateConfig, id: string) =>
  config.sections.find((section) => section.id === id)?.label?.trim() ?? ''

export const sectionShown = (config: TemplateConfig, id: string) =>
  config.sections.some((section) => section.id === id && section.visible)

export const documentNumberLabel = (config: TemplateConfig) =>
  labelOf(config, 'doc.number') || config.number_label.trim()
