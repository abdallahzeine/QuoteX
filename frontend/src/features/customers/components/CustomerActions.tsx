import { useState, type FormEvent } from 'react'
import {
  createCustomerAction,
  deleteCustomerAction,
  updateCustomerAction,
  type CustomerAction,
} from '../../../api/customers'
import { ConfirmDialog } from '../../../components/ui/ConfirmDialog'
import { Panel } from '../../../components/ui/Panel'
import {
  btnPrimary,
  btnSecondary,
  inputClass,
  textareaClass,
} from '../../../components/ui/classes'
import { useToast } from '../../../components/ui/ToastProvider'
import { apiErrorMessage, parseApiError } from '../../../shared/apiError'
import { formatDate } from '../../../shared/format'

type CustomerActionsProps = {
  customerId: number
  initialActions: CustomerAction[]
}

function isOverdue(iso: string | null, done: boolean) {
  if (!iso || done) return false
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return new Date(iso + 'T00:00:00') < today
}

export function CustomerActions({
  customerId,
  initialActions,
}: CustomerActionsProps) {
  const toast = useToast()
  const [actions, setActions] = useState<CustomerAction[]>(initialActions)

  // Quick-add form
  const [title, setTitle] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [adding, setAdding] = useState(false)
  const [addFieldErrors, setAddFieldErrors] = useState<Record<string, string[]>>(
    {},
  )

  // Inline edit
  const [editId, setEditId] = useState<number | null>(null)
  const [editTitle, setEditTitle] = useState('')
  const [editNote, setEditNote] = useState('')
  const [editDueDate, setEditDueDate] = useState('')
  const [editDone, setEditDone] = useState(false)
  const [editSaving, setEditSaving] = useState(false)
  const [editFieldErrors, setEditFieldErrors] = useState<
    Record<string, string[]>
  >({})

  // Delete
  const [pendingDelete, setPendingDelete] = useState<CustomerAction | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)

  const openActions = actions.filter((a) => !a.done)
  const doneActions = actions.filter((a) => a.done)

  async function onAdd(e: FormEvent) {
    e.preventDefault()
    setAdding(true)
    setAddFieldErrors({})
    try {
      const res = await createCustomerAction(customerId, {
        title: title.trim(),
        due_date: dueDate || null,
      })
      setActions((prev) => [res.data, ...prev])
      setTitle('')
      setDueDate('')
      toast.success('Action added.')
    } catch (err) {
      const parsed = parseApiError(err, 'Failed to add action.')
      setAddFieldErrors(parsed.fields)
      if (!parsed.fields.title) toast.error(parsed.message)
    } finally {
      setAdding(false)
    }
  }

  function startEdit(action: CustomerAction) {
    setEditId(action.id)
    setEditTitle(action.title)
    setEditNote(action.note)
    setEditDueDate(action.due_date ?? '')
    setEditDone(action.done)
    setEditFieldErrors({})
  }

  function cancelEdit() {
    setEditId(null)
    setEditFieldErrors({})
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    if (editId === null) return
    setEditSaving(true)
    setEditFieldErrors({})
    try {
      const res = await updateCustomerAction(customerId, editId, {
        title: editTitle.trim(),
        note: editNote,
        due_date: editDueDate || null,
        done: editDone,
      })
      setActions((prev) =>
        prev.map((a) => (a.id === editId ? res.data : a)),
      )
      setEditId(null)
      toast.success('Action updated.')
    } catch (err) {
      const parsed = parseApiError(err, 'Failed to update action.')
      setEditFieldErrors(parsed.fields)
      if (!parsed.fields.title) toast.error(parsed.message)
    } finally {
      setEditSaving(false)
    }
  }

  async function toggleDone(action: CustomerAction) {
    const next = !action.done
    // Optimistic update for snappy checkbox feedback.
    setActions((prev) =>
      prev.map((a) => (a.id === action.id ? { ...a, done: next } : a)),
    )
    try {
      const res = await updateCustomerAction(customerId, action.id, {
        done: next,
      })
      setActions((prev) =>
        prev.map((a) => (a.id === action.id ? res.data : a)),
      )
    } catch (err) {
      // Revert on failure.
      setActions((prev) =>
        prev.map((a) => (a.id === action.id ? { ...a, done: action.done } : a)),
      )
      toast.error(apiErrorMessage(err, 'Failed to update action.'))
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return
    const action = pendingDelete
    setDeletingId(action.id)
    try {
      await deleteCustomerAction(customerId, action.id)
      setActions((prev) => prev.filter((a) => a.id !== action.id))
      setPendingDelete(null)
      toast.success('Action deleted.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to delete action.'))
    } finally {
      setDeletingId(null)
    }
  }

  function renderActionRow(action: CustomerAction) {
    if (editId === action.id) {
      return (
        <li
          key={action.id}
          className="bg-quotex-bg/40 border border-quotex-border rounded-lg p-4"
        >
          <form onSubmit={saveEdit} className="space-y-3">
            <div>
              <input
                type="text"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                className={inputClass}
                placeholder="Action title"
                required
                autoFocus
              />
              {editFieldErrors.title ? (
                <p className="mt-1 text-xs text-quotex-error">
                  {editFieldErrors.title.join(' ')}
                </p>
              ) : null}
            </div>
            <textarea
              value={editNote}
              onChange={(e) => setEditNote(e.target.value)}
              className={textareaClass}
              placeholder="Optional note"
              rows={2}
            />
            <div className="flex flex-wrap items-center gap-3">
              <input
                type="date"
                value={editDueDate}
                onChange={(e) => setEditDueDate(e.target.value)}
                className={`${inputClass} max-w-[200px]`}
              />
              <label className="inline-flex items-center gap-2 text-sm text-quotex-text">
                <input
                  type="checkbox"
                  checked={editDone}
                  onChange={(e) => setEditDone(e.target.checked)}
                  className="checkbox checkbox-sm checkbox-primary"
                />
                Completed
              </label>
              <div className="ml-auto flex gap-2">
                <button
                  type="button"
                  onClick={cancelEdit}
                  disabled={editSaving}
                  className={btnSecondary}
                >
                  Cancel
                </button>
                <button type="submit" disabled={editSaving} className={btnPrimary}>
                  {editSaving ? (
                    <span
                      className="loading loading-spinner loading-sm"
                      aria-hidden
                    />
                  ) : (
                    'Save'
                  )}
                </button>
              </div>
            </div>
          </form>
        </li>
      )
    }

    const overdue = isOverdue(action.due_date, action.done)

    return (
      <li
        key={action.id}
        className="group flex items-start gap-3 p-3 rounded-lg hover:bg-quotex-bg/30 transition-colors"
      >
        <input
          type="checkbox"
          checked={action.done}
          onChange={() => void toggleDone(action)}
          className="checkbox checkbox-sm checkbox-primary mt-0.5"
          aria-label={`Mark "${action.title}" as ${action.done ? 'open' : 'done'}`}
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`text-sm font-medium break-words ${
                action.done
                  ? 'text-quotex-text-muted line-through'
                  : 'text-quotex-text'
              }`}
            >
              {action.title}
            </span>
            {action.due_date ? (
              <span
                className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${
                  overdue
                    ? 'bg-quotex-error/10 text-quotex-error border-quotex-error/20'
                    : 'bg-quotex-bg text-quotex-text-muted border-quotex-border'
                }`}
              >
                {overdue ? 'Overdue · ' : 'Due '}
                {formatDate(action.due_date, 'short')}
              </span>
            ) : null}
          </div>
          {action.note ? (
            <p className="mt-1 text-sm text-quotex-text-muted whitespace-pre-line break-words">
              {action.note}
            </p>
          ) : null}
        </div>
        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 focus-within:opacity-100 max-md:opacity-100 transition-opacity">
          <button
            type="button"
            onClick={() => startEdit(action)}
            className="btn btn-xs btn-ghost text-quotex-text-muted hover:text-primary"
            title="Edit action"
          >
            <svg
              className="w-4 h-4"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
              />
            </svg>
          </button>
          <button
            type="button"
            disabled={deletingId === action.id}
            onClick={() => setPendingDelete(action)}
            className="btn btn-xs btn-ghost text-quotex-text-muted hover:text-quotex-error"
            title="Delete action"
          >
            {deletingId === action.id ? (
              <span className="loading loading-spinner loading-xs" aria-hidden />
            ) : (
              <svg
                className="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                  d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                />
              </svg>
            )}
          </button>
        </div>
      </li>
    )
  }

  return (
    <Panel
      header={
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-quotex-text">
            Follow-up Actions
          </h2>
          <span className="bg-quotex-bg px-3 py-1 rounded-full text-sm text-quotex-text-muted">
            {openActions.length} open
          </span>
        </div>
      }
    >
      <div className="p-6 space-y-5">
        <form onSubmit={onAdd} className="flex flex-col sm:flex-row gap-2">
          <div className="flex-1">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className={inputClass}
              placeholder="Add a follow-up action…"
              required
            />
            {addFieldErrors.title ? (
              <p className="mt-1 text-xs text-quotex-error">
                {addFieldErrors.title.join(' ')}
              </p>
            ) : null}
          </div>
          <input
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            className={`${inputClass} sm:max-w-[180px]`}
            aria-label="Due date"
          />
          <button
            type="submit"
            disabled={adding}
            className={btnPrimary}
          >
            {adding ? (
              <span className="loading loading-spinner loading-sm" aria-hidden />
            ) : (
              <span className="inline-flex items-center gap-1">
                <svg
                  className="w-4 h-4"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth="2"
                    d="M12 4v16m8-8H4"
                  />
                </svg>
                Add
              </span>
            )}
          </button>
        </form>

        {actions.length === 0 ? (
          <div className="py-8 text-center">
            <p className="text-quotex-text-muted">
              No actions yet. Add a follow-up task above.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {openActions.length > 0 ? (
              <ul className="space-y-1">{openActions.map(renderActionRow)}</ul>
            ) : null}
            {doneActions.length > 0 ? (
              <details className="group">
                <summary className="cursor-pointer text-sm text-quotex-text-muted hover:text-primary select-none">
                  Completed ({doneActions.length})
                </summary>
                <ul className="mt-2 space-y-1">
                  {doneActions.map(renderActionRow)}
                </ul>
              </details>
            ) : null}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={pendingDelete != null}
        title="Delete Action"
        confirmLabel="Delete"
        busy={deletingId != null}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      >
        Are you sure you want to delete “{pendingDelete?.title}”? This action
        cannot be undone.
      </ConfirmDialog>
    </Panel>
  )
}
