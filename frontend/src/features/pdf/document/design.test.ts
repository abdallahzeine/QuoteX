import { describe, expect, it } from 'vitest'
import { PDF_THEMES } from '../../../components/pdf/themes'
import type { TemplateThemeId } from '../../../api/printTemplates'
import { factoryConfig } from '../testing'
import { contrastRatio, textOn } from './color'
import { resolveDesign } from './design'
import { columnWidths } from './sections/columnWidths'

const themes = Object.keys(PDF_THEMES) as TemplateThemeId[]
const accents = [null, '#ffffff', '#fef08a', '#000000', '#808080', '#767676', '#ff0000', '#00ff00']
const style = factoryConfig('quote').style

describe('theme and accent contrast', () => {
  it('knows all nine presets', () => expect(themes).toHaveLength(9))

  it.each(themes)('keeps every text of %s readable with any accent', (theme) => {
    for (const accent_color of accents) {
      const design = resolveDesign({ ...style, theme, accent_color })
      const { colors } = design.theme
      const pairs: [string, string][] = [
        [design.accentText, '#ffffff'],
        [colors.primaryForeground, colors.primary],
        [colors.foreground, '#ffffff'],
        [colors.foreground, colors.muted],
        [colors.mutedForeground, '#ffffff'],
        [colors.mutedForeground, colors.muted],
        [colors.success, '#ffffff'],
        [colors.warning, '#ffffff'],
      ]
      for (const [text, background] of pairs) {
        expect(contrastRatio(text, background), `${text} on ${background}`).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('puts black on a light accent and white on a dark one', () => {
    expect(textOn('#fef08a')).toBe('#000000')
    expect(textOn('#1e3a5f')).toBe('#ffffff')
  })

  it('ignores an accent that is not a colour', () => {
    expect(resolveDesign({ ...style, accent_color: 'red' }).accent).toBe(PDF_THEMES.modern.colors.primary)
  })
})

describe('columnWidths', () => {
  it('handles very large item lists without stack overflow and sums to 100%', () => {
    const rows = Array.from({ length: 100_000 }, (_, i) => [String(i + 1), 'Item', '10', '12.50'])
    const widths = columnWidths(['index', 'name', 'quantity', 'unit_price'], ['#', 'Item', 'Qty', 'Unit'], rows, {
      width: 500,
      fontSize: 9,
      padding: 6,
    })
    expect(widths).toHaveLength(4)
    const sum = widths.reduce((acc, w) => acc + parseFloat(w), 0)
    expect(sum).toBeCloseTo(100, 1)
  })

  it('sizes blank custom columns evenly when no built-in columns are present', () => {
    const widths = columnWidths(['custom_1', 'custom_2'], ['Checked', 'Notes'], [['', '']], {
      width: 500,
      fontSize: 9,
      padding: 6,
    })
    expect(widths).toEqual(['50.00%', '50.00%'])
  })
})
