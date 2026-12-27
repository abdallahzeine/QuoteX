// The bundled fonts. Takumi reads no system fonts, so every character comes
// from these files. It loads only the files whose characters and weights the
// document uses.

export type FontKind = 'sans' | 'serif'

export const FONT_STACKS: Record<FontKind, string> = {
  sans: 'QxSans, QxSansArabic',
  // IBM Plex Serif has no Greek, which the sans provides.
  serif: 'QxSerif, QxSerifArabic, QxSans',
}

const WEIGHTS = [400, 600, 700] as const

type Range = [number, number]

/** Turns `20-7e a0` into codepoint ranges. */
const ranges = (list: string): Range[] =>
  list.split(' ').map((part) => {
    const [from, to = from] = part.split('-')
    return [parseInt(from, 16), parseInt(to, 16)]
  })

// The unicode-range of each subset, copied from the @fontsource CSS; a test
// keeps them equal.
const SANS = {
  latin:
    '20-7e a0-ff 131 152-153 1d5-1d8 1db-1dc 1fa-1fb 2bb-2bc 2c6 2da 2dc 300-304 308-30a 323 1ea0-1ea1 1ea4-1ead 1eb8-1eb9 1ebe-1ec7 1ecc-1ecd 1ed0-1ed9 2002 2009 200b 2013-2014 2018-201a 201c-201e 2022 2026 2032-2033 2039-203a 2044 20ac 2122 2191 2193 2212 2215 feff fffd',
  'latin-ext':
    '20 a0 100-130 132-151 154-17f 18f 192 1a0-1a1 1af-1b0 1cd-1dc 1fa-1ff 218-21b 237 259 2bc 2c7 2dd 300-301 303-304 308-309 323 1e80-1e85 1e9e 1ef2-1ef9 2020 20a1 20a4 20a6 20a8-20ab 20ad-20ae 20b1-20b2 20b4-20b5 20b8-20ba 20bd 20bf 2113',
  greek: '20 a0 37e 384-38a 38c 38e-3a1 3a3-3ce',
  extra:
    '2d8-2d9 2db 307 30b-30c 312 315 326-328 e3f 2000-2001 2003-2008 200a 200c-200d 2010-2012 2015 2021 2028-2029 202f-2030 2070 2074-2079 2080-2089 2126 212e 2150-2151 2153-215e 2190 2192 2194-2199 21a9-21aa 21b0-21b3 21b6-21b7 21ba-21bb 21c4 21c6 2202 2206 220f 2211 2219-221a 221e 222b 2236 2248 2260 2264-2265 25ca 2713 274c 2b0e-2b11 ece0 efcc fb01-fb02',
}

const SERIF = {
  latin:
    '0 d 20-7e a0-ff 131 152-153 1fa-1fb 2bb-2bc 2c6 2da 2dc 300-304 308-30a 323 1ea0-1ea1 1ea4-1ead 1eb8-1eb9 1ebe-1ec7 1ecc-1ecd 1ed0-1ed9 2013-2014 2018-201a 201c-201e 2022 2026 2032-2033 2039-203a 2044 20ac 2122 2191 2193 2212',
  'latin-ext':
    '0 d 20 a0 100-130 132-151 154-17e 18f 192 1a0-1a1 1af-1b0 1fa-1ff 218-21b 237 259 2bc 2c7 2dd 300-301 303-304 308-309 323 1e80-1e85 1e9e 1ef2-1ef9 2020 20a1 20a4 20a6 20a8-20ab 20ad-20ae 20b1-20b2 20b4-20b5 20b8-20ba 20bd 20bf 2113',
  extra:
    '2d8-2d9 2db 307 30b-30c 312 315 326-328 3c0 e3f 2021 2030 2070 2074-2079 2080-2089 2126 212e 2150-2151 2153-215e 2190 2192 2194-2199 21a9-21aa 21b0-21b3 21b6-21b7 21ba-21bb 21c4 21c6 2202 2206 220f 2211 221a 221e 222b 2248 2260 2264-2265 25ca 2713 274c 2b0e-2b11 ece0 efcc f6d7-f6d8 fb01-fb02',
}

const SANS_ARABIC = {
  arabic:
    '0 d 20 a0 600-604 606-61b 61e-6a1 6a3-6ff 750-77f 8a0 8a2-8ac 8b3 8e4-8fe 2010 fb51 fb53-fb55 fb57-fb59 fb5b-fb5d fb5f-fb61 fb63-fb65 fb67-fb69 fb6b-fb6d fb6f-fb71 fb73-fb75 fb77-fb79 fb7b-fb7d fb7f-fb81 fb83 fb85 fb87 fb89 fb8b fb8d fb8f-fb91 fb93-fb95 fb97-fb99 fb9b-fb9d fb9f fba1 fba5 fba7-fba9 fbab-fbad fbaf fbb1-fbc1 fbd4-fbd6 fbd8 fbda fbdc fbdf fbe1 fbe3 fbe5-fbe9 fbfd-fbff fc03-fc04 fc09-fc0a fc0f-fc10 fc13-fc14 fc31-fc32 fc35-fc36 fc3d-fc3e fc42-fc44 fc4f-fc50 fc59-fc5d fc64-fc65 fc67-fc6b fc6d-fc71 fc73-fc77 fc79-fc7b fc83-fc84 fc8a-fc8b fc8d-fc92 fc94-fc96 fccc fcd9 fcf2-fcf4 fcfb-fcfe fd05-fd08 fd0d-fd10 fd17-fd1a fd21-fd24 fd29-fd2c fd3c-fd3f fdf1-fdf2 fdf4 fdfa-fdfd fe70-fe74 fe76-fefc',
}

const SERIF_ARABIC = {
  arabic:
    '0 d 20 a0 600-6ff 750-77f 870-88e 890-891 898-8e1 8e3-8ff 200c-200e 2010 204f 2e41 fb50-fbc2 fbd3-fd8f fd92-fdc7 fdcf fdf0-fdff fe70-fe74 fe76-fefc 10efd-10eff',
}

type FontFace = {
  /** Which choice of font brings this file into a render. */
  kind: FontKind
  name: string
  weight: number
  package: string
  subset: string
  /** Path inside node_modules. */
  file: string
  unicodeRange: Range[]
}

function faces(
  kind: FontKind,
  name: string,
  pkg: string,
  subsets: Record<string, string>,
): FontFace[] {
  return Object.entries(subsets).flatMap(([subset, list]) =>
    WEIGHTS.map((weight) => ({
      kind,
      name,
      weight,
      package: pkg,
      subset,
      file: `@fontsource/${pkg}/files/${pkg}-${subset}-${weight}-normal.woff2`,
      unicodeRange: ranges(list),
    })),
  )
}

const ALL_FACES: FontFace[] = [
  ...faces('sans', 'QxSans', 'ibm-plex-sans', SANS),
  ...faces('sans', 'QxSansArabic', 'ibm-plex-sans-arabic', SANS_ARABIC),
  ...faces('serif', 'QxSerif', 'ibm-plex-serif', SERIF),
  ...faces('serif', 'QxSerifArabic', 'noto-naskh-arabic', SERIF_ARABIC),
]

/** The files a document set in these font choices may read. */
export function fontFacesFor(kinds: Set<FontKind>): FontFace[] {
  // The serif stack ends in the sans, for Greek.
  return ALL_FACES.filter((face) => face.kind === 'sans' || kinds.has(face.kind))
}

export const FONT_FILES = ALL_FACES.map((face) => face.file)
