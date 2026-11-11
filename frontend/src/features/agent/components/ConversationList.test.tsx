import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ConversationList from './ConversationList'
import { RuntimeHarness, railDefaults } from '../chatHarness'
import { conversation } from '../testSupport'

afterEach(cleanup)
const other = { ...conversation, id: 8, title: 'Second chat' }
const discovery = (overrides = {}): Parameters<typeof ConversationList>[0]['discovery'] => ({
  conversations: [conversation, other], setConversations: vi.fn(), search: '', setSearch: vi.fn(), archived: false,
  setArchived: vi.fn(), page: 1, setPage: vi.fn(), more: false, ...overrides,
})
function rail(options: { selected?: number | null; archived?: boolean; discover?: object } = {}) {
  const callbacks = railDefaults()
  const { selected = 7, archived = false, discover = {} } = options
  render(<MemoryRouter>
    <RuntimeHarness rail={{ ...callbacks, conversations: [conversation, other], selected, archived }}>
      <ConversationList discovery={discovery({ archived, ...discover })} selected={selected} busy={false} loading={false} />
    </RuntimeHarness>
  </MemoryRouter>)
  return callbacks
}

describe('conversation rail on the stock thread list', () => {
  it('lists the conversations and switches to the one that is picked', async () => {
    const { onSwitch } = rail()
    const user = userEvent.setup()
    expect(screen.getByRole('button', { name: 'Quote review' })).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Second chat' }))
    expect(onSwitch).toHaveBeenCalledExactlyOnceWith(8)
  })
  it('creates a conversation from the stock New button', async () => {
    const { onCreate } = rail()
    await userEvent.setup().click(screen.getByRole('button', { name: /new conversation/i }))
    expect(onCreate).toHaveBeenCalledTimes(1)
  })
  it('archives a conversation from its menu', async () => {
    const { onArchive } = rail()
    const user = userEvent.setup()
    await user.click(screen.getAllByRole('button', { name: /more options/i })[1])
    await user.click(await screen.findByRole('menuitem', { name: /^archive$/i }))
    expect(onArchive).toHaveBeenCalledExactlyOnceWith(8, true)
  })
  it('offers Unarchive instead of Archive in the archived view', async () => {
    const { onArchive } = rail({ archived: true })
    const user = userEvent.setup()
    await user.click(screen.getAllByRole('button', { name: /more options/i })[0])
    expect(screen.queryByRole('menuitem', { name: /^archive$/i })).toBeNull()
    await user.click(await screen.findByRole('menuitem', { name: /^unarchive$/i }))
    expect(onArchive).toHaveBeenCalledExactlyOnceWith(7, false)
  })
  it('keeps QuoteX search, archived toggle and pager around the stock list', async () => {
    const setSearch = vi.fn(), setPage = vi.fn(), setArchived = vi.fn()
    rail({ discover: { setSearch, setPage, setArchived, page: 2, more: true } })
    const user = userEvent.setup()
    await user.type(screen.getByRole('searchbox', { name: /search conversations/i }), 'A')
    expect(setSearch).toHaveBeenCalledWith('A')
    await user.click(screen.getByRole('checkbox', { name: /archived conversations/i }))
    expect(setArchived).toHaveBeenCalledWith(true)
    await user.click(screen.getByRole('button', { name: /^previous$/i }))
    await user.click(screen.getByRole('button', { name: /^next$/i }))
    expect(setPage).toHaveBeenCalledTimes(4)
    expect(screen.getByRole('link', { name: /settings/i })).toHaveAttribute('href', '/agent/settings/')
  })
})
