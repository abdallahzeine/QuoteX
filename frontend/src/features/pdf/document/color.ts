// Colour helpers. All colours are `#rrggbb`.

const channels = (hex: string) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16))

export const isHexColor = (value: unknown): value is string =>
  typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value)

/** `amount` of `b` mixed into `a`. */
export function mix(a: string, b: string, amount: number): string {
  const to = channels(b)
  return `#${channels(a)
    .map((value, i) => Math.round(value + (to[i] - value) * amount).toString(16).padStart(2, '0'))
    .join('')}`
}

function luminance(hex: string) {
  const [r, g, b] = channels(hex).map((value) => {
    const s = value / 255
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export function contrastRatio(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (light + 0.05) / (dark + 0.05)
}

/** Black or white, whichever reads better on `background`. */
export function textOn(background: string): string {
  return contrastRatio(background, '#000000') >= contrastRatio(background, '#ffffff')
    ? '#000000'
    : '#ffffff'
}

/** `color`, darkened just enough to reach `ratio` against a light background. */
export function readableOn(color: string, background: string, ratio = 4.5): string {
  for (let step = 0; step <= 20; step += 1) {
    const candidate = mix(color, '#000000', step / 20)
    if (contrastRatio(candidate, background) >= ratio) return candidate
  }
  return '#000000'
}
