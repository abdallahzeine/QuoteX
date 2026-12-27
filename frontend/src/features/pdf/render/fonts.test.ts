// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { readModule, readText } from '../testing'
import { FONT_URLS } from './fontUrls'
import { FONT_FILES, fontFacesFor } from './fonts'

describe('bundled fonts', () => {
  it('has a browser URL for every file, and the file exists', () => {
    expect(Object.keys(FONT_URLS).sort()).toEqual([...FONT_FILES].sort())
    for (const file of FONT_FILES) expect(readModule(file).length).toBeGreaterThan(1000)
  })

  it('claims the same characters as the @fontsource CSS', () => {
    const hex = (value: number) => value.toString(16)
    for (const face of fontFacesFor(new Set(['sans', 'serif']))) {
      const css = readText(`@fontsource/${face.package}/${face.subset}-${face.weight}.css`)
      const expected = /unicode-range:\s*([^;]+);/.exec(css)?.[1]
      const actual = face.unicodeRange
        .map(([from, to]) => (from === to ? `U+${hex(from)}` : `U+${hex(from)}-${hex(to)}`))
        .join(', ')
      expect(actual, face.file).toBe(expected?.toLowerCase().replaceAll('u+', 'U+'))
    }
  })

  it('brings the serif files only into a serif document', () => {
    expect(fontFacesFor(new Set(['sans'])).some((face) => face.kind === 'serif')).toBe(false)
  })
})
