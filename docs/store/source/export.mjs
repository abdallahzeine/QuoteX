// Renders every slide to ../N-name.png at 3840x2160.
// Usage: npm i playwright-core && node export.mjs [1-cover ...]
// Uses the installed Edge; set BROWSER_CHANNEL=chrome to use Chrome instead.
import { readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { chromium } from 'playwright-core'

const here = dirname(fileURLToPath(import.meta.url))
const wanted = process.argv.slice(2)
const slides = readdirSync(here)
  .filter((f) => /^\d+-.*\.html$/.test(f))
  .map((f) => f.replace('.html', ''))
  .filter((name) => !wanted.length || wanted.includes(name))

const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL ?? 'msedge' })
const context = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2 })
await Promise.all(slides.map(async (name) => {
  const page = await context.newPage()
  await page.goto(pathToFileURL(join(here, `${name}.html`)).href)
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: join(here, '..', `${name}.png`) })
  console.log(`${name}.png`)
}))
await browser.close()
