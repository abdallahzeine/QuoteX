import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { Thread } from './thread.aui'
import { RuntimeHarness } from '../../chatHarness'

afterEach(cleanup)
// Assistant text is rendered by the stock markdown-text component inside the stock thread.
const reply = (text: string) => render(<RuntimeHarness entries={[{ seq: 1, role: 'assistant', text, calls: [] }]}><Thread autoFocus={false} /></RuntimeHarness>)

describe('untrusted assistant markdown', () => {
  it('renders GFM tables, task lists, strikethrough and fenced code', async () => {
    reply('| Name | Count |\n| --- | --- |\n| Quotes | 3 |\n\n- [x] Done\n\n~~old~~\n\n```json\n{"ok":true}\n```')
    expect(await screen.findByRole('table')).toHaveTextContent('Quotes')
    expect(screen.getByRole('checkbox')).toBeChecked()
    expect(screen.getByRole('checkbox')).toBeDisabled()
    expect(screen.getByText('old').tagName).toBe('DEL')
    expect(screen.getByText('{"ok":true}').tagName).toBe('CODE')
  })
  it('disables raw HTML and unsafe URLs while retaining safe links', async () => {
    const { container } = reply('<script>globalThis.pwned=true</script>\n\n<img src=x onerror="globalThis.pwned=true">\n\n<a href="javascript:alert(1)">HTML link</a>\n\n[bad](javascript:alert%281%29) [good](https://example.org)')
    expect(await screen.findByRole('link', { name: 'good' })).toHaveAttribute('href', 'https://example.org')
    expect(container.querySelector('script, img, [onerror], [onclick]')).toBeNull()
    for (const link of container.querySelectorAll('a')) expect(link.getAttribute('href') ?? '').not.toMatch(/^javascript:/i)
    expect(globalThis).not.toHaveProperty('pwned')
  })
  it('sends every link URL through safeUrl and opens web links safely', async () => {
    const { container } = reply('[web](https://example.org/a) [mail](mailto:a@example.org) [local](/quotes/9/) [proto](//evil.example/x) [data](data:text/html;base64,AAAA)')
    const web = await screen.findByRole('link', { name: 'web' })
    expect(web).toHaveAttribute('target', '_blank')
    expect(web).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.getByRole('link', { name: 'local' })).not.toHaveAttribute('target')
    const hrefs = [...container.querySelectorAll('a')].map(a => a.getAttribute('href') ?? '')
    expect(hrefs.filter(Boolean).sort()).toEqual(['/quotes/9/', 'https://example.org/a', 'mailto:a@example.org'])
  })
  it('does not render images, so a model cannot make the page fetch a remote URL', async () => {
    const { container } = reply('![pixel](https://tracker.example/p.png)\n\nafter')
    await screen.findByText('after')
    expect(container.querySelector('img')).toBeNull()
  })
  it('keeps model instructions inside code as inert text', async () => {
    const { container } = reply('```html\n<img src=x onerror="alert(1)">\n```')
    await screen.findByText(/onerror/)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('code')).toHaveTextContent('<img src=x onerror="alert(1)">')
  })
})
