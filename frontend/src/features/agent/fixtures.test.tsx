import { cleanup, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { api } from '../../api/client'
import { body, event, eventPage, page, renderPage, urlOf, wire } from './testSupport'

afterEach(cleanup)
it('runs the existing jsdom/setup and feature router/provider harness', () => {
  renderPage(<label>Message<textarea aria-label="Message" /></label>)
  expect(screen.getByRole('textbox', { name: 'Message' })).toBeVisible()
  const dialog = document.createElement('dialog'); dialog.showModal()
  expect(dialog.open).toBe(true); dialog.close(); expect(dialog.open).toBe(false)
})
it('uses real event/page envelopes, with version inside payload', () => {
  expect(event(1, 'run.status', { status: 'queued' })).toMatchObject({ seq: 1, payload: { v: 1, status: 'queued' } })
  expect(eventPage([], 'running', false, 50)).toMatchObject({ next_seq: 50, has_more: false })
  expect(page([])).toMatchObject({ results: [], page: 1, has_next: false, page_size: 50 })
})
it('intercepts only the existing shared Axios adapter and restores it', async () => {
  const original = api.defaults.adapter
  const transport = wire({ 'POST /api/agent/conversations/': config => {
    expect(body(config)).toEqual({ title: 'Draft' })
    expect(urlOf(config).query.get('page')).toBe('2')
    return { id: 7 }
  } })
  try {
    expect((await api.post('/api/agent/conversations/', { title: 'Draft' }, { params: { page: 2 } })).data).toEqual({ id: 7 })
  } finally { transport.restore() }
  expect(api.defaults.adapter).toBe(original)
})
