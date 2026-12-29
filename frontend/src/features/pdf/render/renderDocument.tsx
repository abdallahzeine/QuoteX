// The renderer core: plain data and bytes in, PDF bytes out. It runs in the
// worker and in Node tests; whoever calls it initializes the engine first.
import { measure, render } from 'takumi-pdf/no-init'
import { PdfcnThemeProvider } from '../../../components/pdf/theme-provider'
import { BusinessDocument, pageMargins } from '../document/BusinessDocument'
import { FooterBand, RunningHeaderBand, hasFooter, hasRunningHeader } from '../document/PageBands'
import {
  labelOf,
  sectionLabel,
  sectionShown,
  shows,
  valueOf,
  type PdfLogo,
  type SectionProps,
} from '../document/config'
import { resolveDesign } from '../document/design'
import type { PdfRenderInput } from '../types'
import { fontFacesFor } from './fonts'
import { imageSize } from './imageSize'
import { normalizeStrings } from './normalize'

export type RenderResources = {
  /** Reads a font file named by its path inside node_modules. */
  loadFont: (file: string) => Promise<Uint8Array>
  /** The company logo as PNG, JPEG or GIF. */
  logo?: Uint8Array | null
  /** The creation date written into the file. */
  now?: Date
  signal?: AbortSignal
}

const LOGO_SRC = 'company-logo'
/** How far from the page edge the engine draws a band, in CSS px. */
const BAND_INSET = 20
/** Room between a page band and the body, in CSS px. */
const BAND_GAP = 4
const MAX_BAND_CACHE = 64

const bandHeightCache = new Map<string, number>()

function headerCacheKey(size: string, props: SectionProps) {
  const { config, model, design } = props
  return JSON.stringify([
    'h',
    size,
    design.margin.left,
    design.margin.right,
    design.theme.typography.body.fontFamily,
    design.text.small,
    valueOf(config, 'company.name', model.company.name),
    valueOf(config, 'doc.title', config.title),
    valueOf(config, 'doc.number', model.number),
  ])
}

function footerCacheKey(size: string, props: SectionProps) {
  const { config, design } = props
  return JSON.stringify([
    'f',
    size,
    design.margin.left,
    design.margin.right,
    design.theme.typography.body.fontFamily,
    design.text.small,
    sectionLabel(config, 'footer'),
    config.footer_text.trim(),
    shows(config, 'doc.page_number'),
    labelOf(config, 'doc.page_number'),
  ])
}

function cacheBandHeight(key: string, height: number) {
  if (bandHeightCache.size >= MAX_BAND_CACHE && !bandHeightCache.has(key)) {
    const oldest = bandHeightCache.keys().next().value
    if (oldest !== undefined) bandHeightCache.delete(oldest)
  }
  bandHeightCache.set(key, height)
}

async function draw(
  { config, model }: PdfRenderInput,
  logoBytes: Uint8Array | null,
  { loadFont, now, signal }: RenderResources,
) {
  const design = resolveDesign(config.style)
  const { theme } = design
  const props: SectionProps = { config, model, design }
  const pixels = logoBytes ? imageSize(logoBytes) : null
  const logo: PdfLogo | null = pixels ? { src: LOGO_SRC, ...pixels } : null
  const themed = (children: React.ReactNode) => (
    <PdfcnThemeProvider theme={theme}>{children}</PdfcnThemeProvider>
  )

  const size = config.style.page_size === 'letter' ? 'letter' : 'a4'
  const fonts = fontFacesFor(design.fonts).map((face) => ({
    name: face.name,
    weight: face.weight,
    unicodeRange: face.unicodeRange,
    key: face.file,
    data: () => loadFont(face.file),
  }))
  const footer = hasFooter(props) ? themed(<FooterBand {...props} />) : false
  const header = hasRunningHeader(props) ? themed(<RunningHeaderBand {...props} />) : false

  // A band is drawn inside the page margin, so long footer text or a long
  // title needs a wider one. Band heights depend only on band text and page
  // geometry, so cache them across renders to avoid two extra measure passes.
  const margin = pageMargins(design)
  const fit = async (band: typeof footer, key: string, least: number) => {
    if (!band) return least
    let height = bandHeightCache.get(key)
    if (height === undefined) {
      height = (await measure(band, { size, fonts, lang: 'en' })).height
      cacheBandHeight(key, height)
    }
    return Math.max(least, BAND_INSET + height + BAND_GAP)
  }
  margin.top = await fit(header, headerCacheKey(size, props), margin.top)
  margin.bottom = await fit(footer, footerCacheKey(size, props), margin.bottom)
  signal?.throwIfAborted()

  return render(themed(<BusinessDocument {...props} logo={logo} />), {
    size,
    margin,
    footer,
    header,
    // The running header belongs on the pages after the first.
    pages: { first: { header: false } },
    fonts,
    images: logo && logoBytes ? [{ src: LOGO_SRC, data: logoBytes }] : [],
    // A character no font covers is drawn as a placeholder, never an error.
    uncoveredText: 'placeholder',
    lang: 'en',
    metadata: {
      title: [config.title, model.number].filter(Boolean).join(' '),
      authors: model.company.name ? [model.company.name] : [],
      creationDate: (now ?? new Date()).toISOString(),
    },
    signal,
  })
}

async function renderOnce(input: PdfRenderInput, resources: RenderResources) {
  resources.signal?.throwIfAborted()
  const data = normalizeStrings(input)
  const wanted = sectionShown(data.config, 'header') && shows(data.config, 'company.logo')
  const logo = wanted ? (resources.logo ?? null) : null
  try {
    return await draw(data, logo, resources)
  } catch (error) {
    if (!logo || resources.signal?.aborted) throw error
    // A logo the engine cannot decode must not cost the user the document.
    return draw(data, null, resources)
  }
}

let previous: Promise<unknown> = Promise.resolve()

/**
 * Renders one document at a time: the pdfcn theme is a module variable that
 * the serializer reads, so two renders must not overlap.
 */
export function renderDocument(
  input: PdfRenderInput,
  resources: RenderResources,
): Promise<Uint8Array<ArrayBuffer>> {
  const result = previous.then(() => renderOnce(input, resources))
  previous = result.catch(() => {})
  return result
}
