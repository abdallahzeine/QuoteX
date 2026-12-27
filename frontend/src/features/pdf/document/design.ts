import type { TemplateStyle } from '../../../api/printTemplates'
import type { CellPadding } from '../../../components/pdf/table.types'
import { PDF_THEMES } from '../../../components/pdf/themes'
import type { PdfcnTheme } from '../../../components/pdf/types'
import { FONT_STACKS, type FontKind } from '../render/fonts'
import { contrastRatio, isHexColor, mix, readableOn, textOn } from './color'

const WHITE = '#ffffff'

const SERIF_FAMILIES = new Set(['Times-Roman', 'Merriweather', 'Playfair Display', 'Lora'])

/** Page widths in points. */
const PAGES = { a4: { width: 595.3 }, letter: { width: 612 } }

const DENSITIES = {
  compact: { text: -2, space: 0.55, margin: 0.68, cell: { x: 5, y: 3 } },
  comfortable: { text: -1.25, space: 0.75, margin: 0.8, cell: { x: 7, y: 5 } },
  spacious: { text: -0.5, space: 1, margin: 1, cell: { x: 8, y: 7.5 } },
}

const LOGO_BOXES = {
  small: { width: 110, height: 34 },
  medium: { width: 160, height: 52 },
  large: { width: 220, height: 76 },
}

export type Design = {
  /** The preset with the template's colour, font and density applied. Sizes in points. */
  theme: PdfcnTheme
  /** The chosen colour, for fills and rules. */
  accent: string
  /** The chosen colour, darkened when needed to be read on white. */
  accentText: string
  fonts: Set<FontKind>
  /** Point sizes. */
  text: { body: number; small: number; heading: number; name: number; title: number; total: number }
  space: { section: number; block: number; column: number }
  cell: CellPadding
  page: { width: number }
  margin: { top: number; right: number; bottom: number; left: number }
  contentWidth: number
  logoBox: { width: number; height: number }
}

export function resolveDesign(style: TemplateStyle): Design {
  const preset: PdfcnTheme = PDF_THEMES[style.theme] ?? PDF_THEMES.modern
  const density = DENSITIES[style.density] ?? DENSITIES.comfortable
  const kindOf = (family: string): FontKind => {
    if (style.font === 'sans' || style.font === 'serif') return style.font
    return SERIF_FAMILIES.has(family) ? 'serif' : 'sans'
  }
  const bodyKind = kindOf(preset.typography.body.fontFamily)
  const headingKind = kindOf(preset.typography.heading.fontFamily)

  const chosen = isHexColor(style.accent_color) ? style.accent_color.toLowerCase() : null
  const accent = chosen ?? preset.colors.primary
  const themeOnAccent = preset.colors.primaryForeground
  const onAccent =
    !chosen && contrastRatio(themeOnAccent, accent) >= 4.5 ? themeOnAccent : textOn(accent)

  const muted = mix(preset.colors.muted, preset.colors.border, 0.4)
  const colors = {
    ...preset.colors,
    foreground: readableOn(preset.colors.foreground, muted, 7),
    muted,
    mutedForeground: readableOn(preset.colors.mutedForeground, muted),
    primary: accent,
    primaryForeground: onAccent,
    success: readableOn(preset.colors.success, WHITE),
    warning: readableOn(preset.colors.warning, WHITE),
  }

  const body = preset.typography.body.fontSize + density.text
  const theme: PdfcnTheme = {
    ...preset,
    colors,
    typography: {
      body: { ...preset.typography.body, fontFamily: FONT_STACKS[bodyKind], fontSize: body },
      heading: { ...preset.typography.heading, fontFamily: FONT_STACKS[headingKind] },
    },
  }

  const page = PAGES[style.page_size] ?? PAGES.a4
  // The presets' generous margins are capped: a document this dense needs the width.
  const room = (value: number, least: number, most: number) =>
    Math.min(most, Math.max(least, value * density.margin))
  const side = room(preset.spacing.page.marginLeft, 32, 50)
  const margin = {
    // Pages after the first hold the running header in this margin.
    top: room(preset.spacing.page.marginTop, style.running_header ? 52 : 40, 56),
    right: side,
    bottom: room(preset.spacing.page.marginBottom, 44, 58),
    left: side,
  }

  return {
    theme,
    accent,
    accentText: readableOn(accent, WHITE),
    fonts: new Set([bodyKind, headingKind]),
    text: {
      body,
      small: body - 1,
      heading: body - 1,
      name: body + 2.5,
      title: Math.min(26, Math.max(18, preset.typography.heading.fontSize.h2)),
      total: body + 5,
    },
    space: {
      section: Math.min(26, preset.spacing.sectionGap) * density.space,
      block: preset.spacing.paragraphGap * density.space,
      column: 24,
    },
    cell: density.cell,
    page,
    margin,
    contentWidth: page.width - margin.left - margin.right,
    logoBox: LOGO_BOXES[style.logo_size] ?? LOGO_BOXES.medium,
  }
}
