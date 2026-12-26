import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Thread } from '../components/assistant-ui/thread.aui'
import { RuntimeHarness } from '../chatHarness'
import type { ThreadEntry } from './assistantMessages'
import type { ToolCall } from '../api'

afterEach(cleanup)
const entry = (seq: number, role: 'user' | 'assistant', text: string, calls: ToolCall[] = []): ThreadEntry => ({ seq, role, text, calls })
const view = (props: Partial<Parameters<typeof RuntimeHarness>[0]> = {}) =>
  render(<RuntimeHarness {...props}><Thread autoFocus={false} /></RuntimeHarness>)

describe('external store runtime wiring', () => {
  it('sends through onNew: the typed text reaches the existing send path', async () => {
    const onSend = vi.fn(async () => true)
    view({ onSend })
    const user = userEvent.setup()
    await user.type(screen.getByRole('textbox', { name: /message input/i }), 'Review this')
    await user.click(screen.getByRole('button', { name: /^send message$/i }))
    expect(onSend).toHaveBeenCalledExactlyOnceWith('Review this')
  })
  it('sends with Enter and keeps Shift+Enter as a new line', async () => {
    const onSend = vi.fn(async () => true)
    view({ onSend })
    const user = userEvent.setup()
    const input = screen.getByRole('textbox', { name: /message input/i })
    await user.type(input, 'one{Shift>}{Enter}{/Shift}two')
    expect(input).toHaveValue('one\ntwo')
    expect(onSend).not.toHaveBeenCalled()
    await user.type(input, '{Enter}')
    expect(onSend).toHaveBeenCalledExactlyOnceWith('one\ntwo')
  })
  it('hands the text back to the composer when the send path rejects it', async () => {
    view({ onSend: async () => false })
    const user = userEvent.setup()
    const input = screen.getByRole('textbox', { name: /message input/i })
    await user.type(input, 'Keep me')
    await user.click(screen.getByRole('button', { name: /^send message$/i }))
    expect(await screen.findByDisplayValue('Keep me')).toBe(input)
  })
  it('stops a run through onCancel and offers no send while it is active', async () => {
    const onCancel = vi.fn()
    view({ active: true, runStatus: 'running', entries: [entry(1, 'user', 'Go'), entry(2, 'assistant', 'Working')], onCancel })
    expect(screen.queryByRole('button', { name: /^send message$/i })).toBeNull()
    await userEvent.setup().click(screen.getByRole('button', { name: /^stop generating$/i }))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })
  it('blocks sending without disabling typing when only sendBlocked is set, and disables the input when disabled', async () => {
    const blocked = view({ sendBlocked: true })
    await userEvent.setup().type(screen.getByRole('textbox', { name: /message input/i }), 'draft')
    expect(screen.getByRole('textbox', { name: /message input/i })).toHaveValue('draft')
    expect(screen.getByRole('button', { name: /^send message$/i })).toBeDisabled()
    blocked.unmount()
    view({ disabled: true })
    expect(screen.getByRole('textbox', { name: /message input/i })).toBeDisabled()
  })
  it('renders user and assistant text, and keeps Copy while offering no edit, reload or branch controls', async () => {
    view({ entries: [entry(1, 'user', 'Check my quotes'), entry(2, 'assistant', 'Here they are')] })
    expect(await screen.findByText('Here they are')).toBeVisible()
    expect(screen.getByText('Check my quotes')).toBeVisible()
    expect(screen.getByRole('button', { name: /^copy$/i })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^(edit|refresh|previous|next)$/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /helpful|voice|attach/i })).toBeNull()
  })
  it('renders an assistant message that has tool calls and no text', async () => {
    const call: ToolCall = { id: 5, name: 'quote_list', status: 'succeeded', source: 'erp', risk: 'read' }
    view({ entries: [entry(1, 'user', 'Go'), entry(2, 'assistant', '', [call])] })
    await userEvent.setup().click(await screen.findByRole('button', { name: /1 tool call/i }))
    expect(screen.getByRole('button', { name: /used tool: quote_list/i })).toBeVisible()
  })
  it('renders model steps for one response together in a single assistant message', async () => {
    const first = { id: 5, name: 'dashboard_get', status: 'succeeded' }
    const second = { id: 6, name: 'invoice_list', status: 'succeeded' }
    const entries = [entry(1, 'user', 'How many invoices?'),
      entry(2, 'assistant', '', [first]), entry(4, 'assistant', '', [second])]
    const renderThread = (steps: ThreadEntry[], active: boolean) => <RuntimeHarness entries={steps}
      active={active} runStatus={active ? 'running' : 'completed'}><Thread autoFocus={false} /></RuntimeHarness>
    const { container, rerender } = render(renderThread(entries.slice(0, 2), true))
    const assistant = container.querySelector('[data-slot="aui_assistant-message-root"]')
    rerender(renderThread(entries, true))
    rerender(renderThread([...entries, entry(6, 'assistant', 'There are 12 invoices.')], false))
    expect(await screen.findByText('There are 12 invoices.')).toBeVisible()
    expect(container.querySelectorAll('[data-slot="aui_assistant-message-root"]')).toHaveLength(1)
    expect(container.querySelector('[data-slot="aui_assistant-message-root"]')).toBe(assistant)
    expect(screen.getAllByRole('button', { name: /2 tool calls/i })).toHaveLength(1)
    expect(container.querySelector('[class~="aui-branch-picker-root"]')).toBeNull()
    await userEvent.setup().click(screen.getByRole('button', { name: /2 tool calls/i }))
    expect(screen.getByRole('button', { name: /used tool: dashboard_get/i })).toBeVisible()
    expect(screen.getByRole('button', { name: /used tool: invoice_list/i })).toBeVisible()
  })
  it('keeps separate user replies separate when joining their assistant steps', async () => {
    const { container } = view({ entries: [entry(1, 'user', 'First question'),
      entry(2, 'assistant', '', [{ id: 5, name: 'dashboard_get', status: 'succeeded' }]),
      entry(4, 'assistant', 'First answer'), entry(5, 'user', 'Second question'),
      entry(6, 'assistant', '', [{ id: 6, name: 'invoice_list', status: 'succeeded' }]),
      entry(8, 'assistant', 'Second answer')] })
    expect(await screen.findByText('Second answer')).toBeVisible()
    expect(screen.getByText('First answer')).toBeVisible()
    const replies = container.querySelectorAll('[data-slot="aui_assistant-message-root"]')
    expect(replies).toHaveLength(2)
    expect(replies[0]).toHaveTextContent('First answer')
    expect(replies[0]).not.toHaveTextContent('Second answer')
    expect(replies[1]).toHaveTextContent('Second answer')
    expect(container.querySelector('[class~="aui-branch-picker-root"]')).toBeNull()
  })
  it('shows the welcome screen for an empty thread and the loading skeleton while history loads', () => {
    const empty = view()
    expect(screen.getByText(/how can i help you today/i)).toBeVisible()
    empty.unmount()
    view({ loading: true, disabled: true })
    expect(screen.getByRole('status')).toHaveTextContent(/loading conversation/i)
  })
})
