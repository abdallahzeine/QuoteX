import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import MarkdownView from './MarkdownView'

afterEach(cleanup)
describe('untrusted assistant markdown', () => {
  it('renders GFM tables, task lists, strikethrough and fenced code', () => {
    render(<MarkdownView content={'| Name | Count |\n| --- | --- |\n| Quotes | 3 |\n\n- [x] Done\n\n~~old~~\n\n```json\n{"ok":true}\n```'} />)
    expect(screen.getByRole('table')).toHaveTextContent('Quotes')
    expect(screen.getByRole('checkbox')).toBeChecked()
    expect(screen.getByRole('checkbox')).toBeDisabled()
    expect(screen.getByText('old').tagName).toBe('DEL')
    expect(screen.getByText('{"ok":true}').tagName).toBe('CODE')
  })
  it('disables raw HTML and unsafe URLs while retaining safe links', () => {
    const { container } = render(<MarkdownView content={'<script>globalThis.pwned=true</script>\n\n<img src=x onerror="globalThis.pwned=true">\n\n<a href="javascript:alert(1)">HTML link</a>\n\n[bad](javascript:alert%281%29) [good](https://example.org)'} />)
    expect(container.querySelector('script, img, [onerror], [onclick]')).toBeNull()
    for (const link of container.querySelectorAll('a')) expect(link.getAttribute('href') ?? '').not.toMatch(/^javascript:/i)
    expect(screen.getByRole('link', { name: 'good' })).toHaveAttribute('href', 'https://example.org')
  })
  it('keeps model instructions inside code as inert text', () => {
    const { container } = render(<MarkdownView content={'```html\n<img src=x onerror="alert(1)">\n```'} />)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('code')).toHaveTextContent('<img src=x onerror="alert(1)">')
  })
})
