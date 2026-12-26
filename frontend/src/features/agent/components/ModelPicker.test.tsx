import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import ModelPicker from './ModelPicker'

afterEach(cleanup)
const options = Array.from({ length: 80 }, (_, index) => ({
  value: String(index), label: `Model ${index}`, search: `server/model-${index}`, group: index < 40 ? 'Local' : 'Cloud',
}))

it('keeps models hidden until opened, caps results and searches the whole catalogue', async () => {
  const change = vi.fn()
  render(<ModelPicker label="Model" value="79" options={options} onChange={change} />)
  const user = userEvent.setup()
  const trigger = screen.getByRole('button', { name: 'Model Model 79' })
  expect(screen.queryByRole('listbox')).toBeNull()
  expect(screen.queryByRole('combobox')).toBeNull()
  await user.click(trigger)
  expect(trigger).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('combobox')).toHaveFocus()
  let list = screen.getByRole('listbox', { name: 'Model' })
  expect(within(list).getAllByRole('option')).toHaveLength(30)
  expect(within(list).getByRole('option', { name: 'Model 79' })).toHaveAttribute('aria-selected', 'true')
  await user.type(screen.getByRole('combobox'), 'cloud SERVER/model-65')
  list = screen.getByRole('listbox', { name: 'Model' })
  expect(within(list).getByRole('option', { name: 'Model 65' })).toBeVisible()
  expect(within(list).queryByRole('option', { name: 'Model 79' })).toBeNull()
  await user.keyboard('{ArrowDown}{Enter}')
  expect(change).toHaveBeenCalledExactlyOnceWith('65')
  expect(screen.queryByRole('listbox')).toBeNull()
  expect(trigger).toHaveFocus()
})

it('keeps the optional first-listed model selectable through Command', async () => {
  const change = vi.fn()
  render(<ModelPicker label="Default model" value="m" options={[
    { value: '', label: 'First listed model' }, { value: 'm', label: 'A model' },
  ]} onChange={change} />)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Default model A model' }))
  await user.type(screen.getByRole('combobox', { name: 'Search default model' }), 'first')
  await user.keyboard('{Enter}')
  expect(change).toHaveBeenCalledExactlyOnceWith('')
})

it('handles empty results, prevents form submission from search and closes with Escape', async () => {
  const submit = vi.fn(event => event.preventDefault())
  render(<form onSubmit={submit}>
    <ModelPicker label="Model" value="0" options={options} onChange={vi.fn()} />
    <button>Save</button>
  </form>)
  const user = userEvent.setup()
  const trigger = screen.getByRole('button', { name: 'Model Model 0' })
  await user.click(trigger)
  await user.type(screen.getByRole('combobox'), 'missing-model{Enter}')
  expect(screen.getByText('No models match your search.')).toBeVisible()
  expect(submit).not.toHaveBeenCalled()
  await user.keyboard('{Escape}')
  expect(trigger).toHaveFocus()
  expect(trigger).toHaveAttribute('aria-expanded', 'false')
  await user.click(trigger)
  expect(screen.getByRole('combobox')).toHaveValue('')
})

it('locks an open picker while busy and keeps the saved value when it is unavailable', async () => {
  const props = { label: 'Model', value: 'removed', options, fallback: 'Removed model', onChange: vi.fn() }
  const { rerender } = render(<ModelPicker {...props} />)
  const user = userEvent.setup()
  const trigger = screen.getByRole('button', { name: 'Model Removed model' })
  await user.click(trigger)
  rerender(<ModelPicker {...props} disabled />)
  expect(trigger).toBeDisabled()
  expect(trigger).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('listbox')).toBeNull()
  expect(props.onChange).not.toHaveBeenCalled()
})
