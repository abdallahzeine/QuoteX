import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Thread } from './assistant-ui/thread.aui'
import { AgentThreadContext } from './agentThreadContext'
import { ToolCallDetails } from './AgentToolDetails'
import { RuntimeHarness } from '../chatHarness'
import { call } from '../testSupport'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('approval controls', () => {
  it('shows the approval copy and decides through onDecide, remembering only an approval', async () => {
    const onDecide = vi.fn()
    render(<ToolCallDetails call={call} awaitingDecision onDecide={onDecide} />)
    const approval = screen.getByRole('region', { name: 'Approval required: quote_delete' })
    expect(within(approval).getByText('Risk: destructive. Review the arguments before continuing.')).toBeVisible()
    const user = userEvent.setup()
    await user.type(within(approval).getByRole('textbox', { name: /reason/i }), 'Reviewed')
    await user.click(within(approval).getByRole('checkbox', { name: 'Always allow this tool in this conversation' }))
    await user.click(within(approval).getByRole('button', { name: 'Approve' }))
    expect(onDecide).toHaveBeenLastCalledWith(91, 'approve', true, 'Reviewed')
    await user.click(within(approval).getByRole('button', { name: 'Deny' }))
    expect(onDecide).toHaveBeenLastCalledWith(91, 'deny', false, 'Reviewed')
  })
  it('uses the default button for Approve, the outline button for Deny, and locks both while busy', () => {
    render(<ToolCallDetails call={call} awaitingDecision busy />)
    expect(screen.getByRole('button', { name: 'Approve' })).toHaveAttribute('data-variant', 'default')
    expect(screen.getByRole('button', { name: 'Deny' })).toHaveAttribute('data-variant', 'outline')
    expect(screen.getByRole('button', { name: 'Approve' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Deny' })).toBeDisabled()
  })
  it('scrolls itself into view when it appears', () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    render(<ToolCallDetails call={call} awaitingDecision />)
    expect(scroll).toHaveBeenCalledTimes(1)
    expect(scroll.mock.contexts[0]).toBe(screen.getByRole('region', { name: /approval required/i }))
  })
  it('renders no controls for a call that is not waiting for a decision', () => {
    render(<ToolCallDetails call={call} />)
    expect(screen.queryByRole('button', { name: /^(approve|deny)$/i })).toBeNull()
  })
})

describe('tool details', () => {
  it('shows source, risk, EXTERNAL marker, summary and error', () => {
    render(<ToolCallDetails call={{ ...call, source: 'mcp:warehouse', status: 'failed', result_summary: 'Stock lookup', error: 'Timed out' }} />)
    expect(screen.getByText(/Source: mcp:warehouse/)).toBeVisible()
    expect(screen.getByText('EXTERNAL')).toBeVisible()
    expect(screen.getByText('Stock lookup')).toBeVisible()
    expect(screen.getByRole('alert')).toHaveTextContent('Timed out')
  })
  it('links records through safeUrl: safe URLs link, unsafe ones render as plain labels', () => {
    render(<ToolCallDetails call={{ ...call, refs: [
      { kind: 'quote', id: 9, label: 'Q-9', url: '/quotes/9/' },
      { kind: 'web', id: 1, label: 'Site', url: 'https://example.org/x' },
      { kind: 'x', id: 2, label: 'Script', url: 'javascript:alert(1)' },
      { kind: 'x', id: 3, label: 'Scheme-relative', url: '//evil.example/x' },
    ] }} />)
    expect(screen.getByRole('link', { name: 'Q-9' })).toHaveAttribute('href', '/quotes/9/')
    expect(screen.getByRole('link', { name: 'Q-9' })).not.toHaveAttribute('target')
    expect(screen.getByRole('link', { name: 'Site' })).toHaveAttribute('target', '_blank')
    expect(screen.queryByRole('link', { name: 'Script' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'Scheme-relative' })).toBeNull()
    expect(screen.getByText('Script')).toBeVisible()
  })
})

describe('inside the stock tool row', () => {
  const awaiting = { ...call, id: 91, message_seq: 2 }
  const mount = (onDecide = vi.fn()) => {
    render(<AgentThreadContext.Provider value={{ calls: new Map([[91, awaiting]]), pendingIds: new Set([91]), busy: false, onDecide }}>
      <RuntimeHarness active runStatus="awaiting_approval" entries={[{ seq: 2, role: 'assistant', text: '', calls: [awaiting] }]}>
        <Thread autoFocus={false} />
      </RuntimeHarness>
    </AgentThreadContext.Provider>)
    return onDecide
  }
  it('opens the waiting call and renders the approval in its expanded body', async () => {
    mount()
    const approval = await screen.findByRole('region', { name: /approval required: quote_delete/i })
    const row = approval.closest('[data-slot="tool-fallback-root"]') as HTMLElement
    expect(row).not.toBeNull()
    expect(within(row).getByRole('button', { name: /quote_delete/ })).toHaveAttribute('aria-expanded', 'true')
    expect(within(row).getByText(/quote_id/)).toBeVisible()
  })
  it('decides through the page callback, not through an assistant-ui tool result', async () => {
    const onDecide = mount()
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Approve' }))
    expect(onDecide).toHaveBeenCalledExactlyOnceWith(91, 'approve', false, '')
  })
})
