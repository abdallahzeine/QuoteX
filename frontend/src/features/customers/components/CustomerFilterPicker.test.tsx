import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { searchQuoteCustomers } from '../../../api/quotes'
import { ToastProvider } from '../../../components/ui/ToastProvider'
import CustomerFilterPicker from './CustomerFilterPicker'

vi.mock('../../../api/quotes', async () => {
  const actual = await vi.importActual<typeof import('../../../api/quotes')>('../../../api/quotes')
  return {
    ...actual,
    searchQuoteCustomers: vi.fn(),
  }
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('CustomerFilterPicker', () => {
  it('opens a searchable modal and hands back the chosen customer', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    vi.mocked(searchQuoteCustomers).mockResolvedValue({
      data: { results: [{ id: 1, name: 'Acme Manufacturing', phone: '+1 555 0100' }] },
    } as never)

    render(
      <ToastProvider>
        <CustomerFilterPicker value="" onChange={onChange} />
      </ToastProvider>,
    )

    const trigger = screen.getByRole('button', { name: 'Filter by customer' })
    expect(trigger).toHaveTextContent('All Customers')

    await user.click(trigger)
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Filter by Customer' })).toBeInTheDocument(),
    )

    await user.type(screen.getByPlaceholderText('Search name or phone...'), 'Acme')
    await waitFor(() => expect(screen.getByText('Acme Manufacturing')).toBeInTheDocument())

    await user.click(screen.getByText('Acme Manufacturing'))
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ id: 1 }))
  })

  it('clears the selection with the inline clear button', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(
      <ToastProvider>
        <CustomerFilterPicker value="Acme" onChange={onChange} />
      </ToastProvider>,
    )

    await user.click(screen.getByRole('button', { name: 'Clear customer filter' }))
    expect(onChange).toHaveBeenCalledWith(null)
  })

  it('removes the filter via the All customers option', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    vi.mocked(searchQuoteCustomers).mockResolvedValue({ data: { results: [] } } as never)

    render(
      <ToastProvider>
        <CustomerFilterPicker value="Acme" onChange={onChange} />
      </ToastProvider>,
    )

    await user.click(screen.getByRole('button', { name: 'Filter by customer' }))
    await user.click(screen.getByRole('button', { name: /All customers/ }))
    expect(onChange).toHaveBeenCalledWith(null)
  })
})