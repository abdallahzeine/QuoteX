import type { TemplateItemColumn, TemplateItemColumnId } from '../../../api/printTemplates'
import { btnSecondary, inputClass } from '../../../components/ui/classes'
import { MoveButtons, panelItem, RemoveButton, Toggle } from './controls'
import { newId, swapped, type PanelProps } from './draft'
import { COLUMN_HEADERS, COLUMN_NAMES, LIMITS, QUOTE_ONLY } from './options'

const BUILT_IN = Object.keys(COLUMN_NAMES) as TemplateItemColumnId[]

export function ColumnsPanel({ draft, updateDraft }: PanelProps) {
  const columns = draft.item_columns
  const missing = BUILT_IN.filter(
    (id) =>
      !columns.some((column) => column.id === id) &&
      (draft.document_type === 'quote' || !QUOTE_ONLY.has(id)),
  )
  const customIds = columns
    .filter((column) => !(column.id in COLUMN_NAMES))
    .map((column) => column.id)

  function columnName(column: TemplateItemColumn) {
    return (
      COLUMN_NAMES[column.id as TemplateItemColumnId] ??
      `Custom column ${customIds.indexOf(column.id) + 1}`
    )
  }

  function setColumns(update: (current: TemplateItemColumn[]) => TemplateItemColumn[]) {
    updateDraft((current) => ({ ...current, item_columns: update(current.item_columns) }))
  }

  function change(id: string, changes: Partial<TemplateItemColumn>) {
    setColumns((current) =>
      current.map((column) => (column.id === id ? { ...column, ...changes } : column)),
    )
  }

  function add(id: string, label: string) {
    setColumns((current) => [...current, { id, visible: true, label }])
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-quotex-text-muted">
        Columns of the items table, in the order they print. The text is the column header.
      </p>
      {columns.length === 0 ? (
        <p className="rounded-lg border border-dashed border-quotex-border px-4 py-6 text-center text-sm text-quotex-text-muted">
          No columns. Add one below.
        </p>
      ) : (
        <ol className="space-y-2" aria-label="Item columns">
          {columns.map((column, index) => {
            const name = columnName(column)
            return (
              <li key={column.id} className={`${panelItem} flex flex-wrap items-center gap-2`}>
                <div className="flex min-w-36 flex-1">
                  <Toggle
                    name={name}
                    checked={column.visible}
                    onChange={(visible) => change(column.id, { visible })}
                  />
                </div>
                <input
                  className={`${inputClass} w-full sm:w-40`}
                  dir="auto"
                  aria-label={`${name} header`}
                  value={column.label}
                  maxLength={LIMITS.label}
                  onChange={(event) => change(column.id, { label: event.target.value })}
                />
                <MoveButtons
                  name={name}
                  first={index === 0}
                  last={index === columns.length - 1}
                  onMove={(offset) =>
                    setColumns((current) => swapped(current, index, index + offset))
                  }
                />
                <RemoveButton
                  label={`Remove ${name}`}
                  onClick={() =>
                    setColumns((current) => current.filter((item) => item.id !== column.id))
                  }
                />
              </li>
            )
          })}
        </ol>
      )}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Add column">
        <span className="text-sm font-medium text-quotex-text">Add:</span>
        {missing.map((id) => (
          <button
            key={id}
            type="button"
            className={`${btnSecondary} btn-sm`}
            aria-label={`Add ${COLUMN_NAMES[id]} column`}
            onClick={() => add(id, COLUMN_HEADERS[id])}
          >
            {COLUMN_NAMES[id]}
          </button>
        ))}
        <button
          type="button"
          className={`${btnSecondary} btn-sm`}
          onClick={() => add(newId('custom', columns), 'New column')}
        >
          Blank column
        </button>
      </div>
    </div>
  )
}
