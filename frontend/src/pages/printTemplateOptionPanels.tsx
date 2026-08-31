import type {
  PrintPresetConfig,
  PrintPresetCustomBlock,
  PrintPresetCustomBlockPlacement,
} from '../api/printTemplates'
import {
  btnSecondary,
  inputClass,
  selectClass,
  textareaClass,
} from '../components/ui/classes'

export type UpdateDraft = (updater: (current: PrintPresetConfig) => PrintPresetConfig) => void

type PanelProps = {
  draft: PrintPresetConfig
  disabled: boolean
  updateDraft: UpdateDraft
}

const PLACEMENT_LABELS: Record<PrintPresetCustomBlockPlacement, string> = {
  header_after: 'After header',
  customer_after: 'After customer block',
  items_after: 'After items table',
  totals_after: 'After totals',
  terms_before: 'Before terms',
  terms_after: 'After terms',
}
const PLACEMENTS: { value: PrintPresetCustomBlockPlacement; label: string }[] = Object.entries(
  PLACEMENT_LABELS,
).map(([value, label]) => ({ value: value as PrintPresetCustomBlockPlacement, label }))

const SECTION_META: Record<string, { label: string; description: string }> = {
  header: { label: 'Header', description: 'Company info, document title, number and date' },
  customer: { label: 'Customer block', description: 'Customer name and phone' },
  items: { label: 'Items table', description: 'The line-item table' },
  totals: { label: 'Totals', description: 'Subtotal, tax and total' },
  payment_status: { label: 'Payment status', description: 'PAID / UNPAID badge (invoices)' },
  terms: { label: 'Terms & conditions', description: 'Terms list' },
  signature: { label: 'Signature block', description: 'Received by / signature / date' },
  footer: { label: 'Footer', description: 'Tax & commercial registration, page number' },
}

type FieldMeta = {
  id: string
  label: string
  description?: string
  /** Whether the renderer prints a label in front of this field's value. */
  editableLabel?: boolean
}

const FIELD_GROUPS: { title: string; fields: FieldMeta[] }[] = [
  {
    title: 'Company',
    fields: [
      { id: 'company.name', label: 'Company name', description: 'Heading with the company name' },
      { id: 'company.logo', label: 'Logo', description: 'Company logo image' },
      { id: 'company.email', label: 'Email' },
      { id: 'company.phone', label: 'Phone' },
      { id: 'company.website', label: 'Website' },
      {
        id: 'company.tax_code',
        label: 'Tax registration',
        description: 'Printed in the footer',
        editableLabel: true,
      },
      {
        id: 'company.commercial_registration',
        label: 'Commercial registration',
        description: 'Printed in the footer',
        editableLabel: true,
      },
    ],
  },
  {
    title: 'Document',
    fields: [
      { id: 'doc.title', label: 'Document title', description: 'Heading text — edit it above' },
      { id: 'doc.number', label: 'Document number', description: 'Numbered line in the header' },
      { id: 'doc.date', label: 'Release date', editableLabel: true },
      { id: 'doc.reference', label: 'Reference', description: 'Parent document reference' },
    ],
  },
  {
    title: 'Customer',
    fields: [
      { id: 'customer.name', label: 'Customer name', editableLabel: true },
      { id: 'customer.phone', label: 'Phone', editableLabel: true },
    ],
  },
  {
    title: 'Totals',
    fields: [
      { id: 'totals.subtotal', label: 'Subtotal', editableLabel: true },
      { id: 'totals.tax', label: 'Tax', editableLabel: true },
      { id: 'totals.total', label: 'Total', editableLabel: true },
    ],
  },
]

export function SectionsPanel({ draft, disabled, updateDraft }: PanelProps) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-quotex-text-muted">
        Show or hide whole blocks of the document. Changes remain in this draft until you save.
      </p>
      <ol className="space-y-2">
        {draft.sections.map((section) => {
          const meta = SECTION_META[section.id]
          const label = meta?.label ?? section.id
          return (
            <li key={section.id} className="rounded-lg border border-quotex-border p-3">
              <div className="flex flex-wrap items-center gap-2">
                <label className="flex min-w-0 flex-1 items-center gap-2 text-sm text-quotex-text">
                  <input
                    type="checkbox"
                    className="checkbox checkbox-primary checkbox-sm checked:bg-primary checked:border-primary"
                    aria-label={`${label} visibility`}
                    checked={section.visible}
                    disabled={disabled}
                    onChange={(event) => {
                      const visible = event.target.checked
                      updateDraft((current) => ({
                        ...current,
                        sections: current.sections.map((item) =>
                          item.id === section.id ? { ...item, visible } : item,
                        ),
                      }))
                    }}
                  />
                  <span className="font-medium">{label}</span>
                </label>
                {section.id === 'customer' ? (
                  <input
                    className={`${inputClass} w-full sm:w-56`}
                    aria-label="Customer block heading label"
                    value={section.label ?? ''}
                    disabled={disabled}
                    maxLength={80}
                    placeholder="Section heading"
                    onChange={(event) => {
                      const value = event.target.value
                      updateDraft((current) => ({
                        ...current,
                        sections: current.sections.map((item) =>
                          item.id === section.id ? { ...item, label: value } : item,
                        ),
                      }))
                    }}
                  />
                ) : null}
              </div>
              {meta?.description ? (
                <p className="mt-1 pl-7 text-xs text-quotex-text-muted">{meta.description}</p>
              ) : null}
            </li>
          )
        })}
      </ol>
    </div>
  )
}

export function FieldsPanel({ draft, disabled, updateDraft }: PanelProps) {
  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-quotex-border p-3">
        <h3 className="mb-2 text-sm font-semibold text-quotex-text">Document heading</h3>
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="block text-xs font-medium text-quotex-text-muted">
            Title text
            <input
              className={`${inputClass} mt-1`}
              aria-label="Document title text"
              value={draft.title}
              disabled={disabled}
              maxLength={80}
              onChange={(event) =>
                updateDraft((current) => ({ ...current, title: event.target.value }))
              }
            />
          </label>
          <label className="block text-xs font-medium text-quotex-text-muted">
            Number prefix
            <input
              className={`${inputClass} mt-1`}
              aria-label="Document number prefix"
              value={draft.number_label}
              disabled={disabled}
              maxLength={80}
              onChange={(event) =>
                updateDraft((current) => ({ ...current, number_label: event.target.value }))
              }
            />
          </label>
        </div>
      </div>

      {FIELD_GROUPS.map((group) => (
        <div key={group.title}>
          <h3 className="mb-2 text-sm font-semibold text-quotex-text">{group.title}</h3>
          <ol className="space-y-2">
            {group.fields.map((field) => {
              const config = draft.fields[field.id]
              if (!config) return null
              return (
                <li key={field.id} className="rounded-lg border border-quotex-border p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="flex min-w-0 flex-1 items-center gap-2 text-sm text-quotex-text">
                      <input
                        type="checkbox"
                        className="checkbox checkbox-primary checkbox-sm checked:bg-primary checked:border-primary"
                        aria-label={`${field.label} visibility`}
                        checked={config.visible}
                        disabled={disabled}
                        onChange={(event) => {
                          const visible = event.target.checked
                          updateDraft((current) => ({
                            ...current,
                            fields: {
                              ...current.fields,
                              [field.id]: { ...current.fields[field.id], visible },
                            },
                          }))
                        }}
                      />
                      <span className="font-medium">{field.label}</span>
                    </label>
                    {field.editableLabel ? (
                      <input
                        className={`${inputClass} w-full sm:w-56`}
                        aria-label={`${field.label} label`}
                        value={config.label ?? ''}
                        disabled={disabled}
                        maxLength={80}
                        placeholder="Label shown on the document"
                        onChange={(event) => {
                          const value = event.target.value
                          updateDraft((current) => ({
                            ...current,
                            fields: {
                              ...current.fields,
                              [field.id]: { ...current.fields[field.id], label: value },
                            },
                          }))
                        }}
                      />
                    ) : null}
                  </div>
                  {field.description ? (
                    <p className="mt-1 pl-7 text-xs text-quotex-text-muted">{field.description}</p>
                  ) : null}
                </li>
              )
            })}
          </ol>
        </div>
      ))}
    </div>
  )
}

export function TextBlocksPanel({ draft, disabled, updateDraft }: PanelProps) {
  const blocks = draft.custom_blocks

  function updateBlock(blockId: string, changes: Partial<PrintPresetCustomBlock>) {
    updateDraft((current) => ({
      ...current,
      custom_blocks: current.custom_blocks.map((block) =>
        block.id === blockId ? { ...block, ...changes } : block,
      ),
    }))
  }

  function removeBlock(blockId: string) {
    updateDraft((current) => ({
      ...current,
      custom_blocks: current.custom_blocks.filter((block) => block.id !== blockId),
    }))
  }

  function moveBlock(index: number, offset: -1 | 1) {
    updateDraft((current) => {
      const nextIndex = index + offset
      if (nextIndex < 0 || nextIndex >= current.custom_blocks.length) return current
      const next = [...current.custom_blocks]
      const [block] = next.splice(index, 1)
      next.splice(nextIndex, 0, block)
      // Re-sequence order so the renderer's sort matches the visible list.
      return { ...current, custom_blocks: next.map((item, order) => ({ ...item, order })) }
    })
  }

  function addBlock() {
    updateDraft((current) => ({
      ...current,
      custom_blocks: [
        ...current.custom_blocks,
        {
          id: `block-${Date.now().toString(36)}`,
          placement: 'items_after',
          title: 'Note',
          content: '',
          order: current.custom_blocks.length,
        },
      ],
    }))
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-quotex-text-muted">
          Add your own text (notes, thanks, bank details…) anywhere in the document.
        </p>
        <button
          type="button"
          className={`${btnSecondary} btn-sm gap-2 whitespace-nowrap`}
          disabled={disabled || blocks.length >= 8}
          onClick={addBlock}
          aria-label="Add text block"
        >
          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
            <path d="M12 5v14M5 12h14" />
          </svg>
          Add text block
        </button>
      </div>

      {blocks.length === 0 ? (
        <p className="rounded-lg border border-dashed border-quotex-border px-4 py-6 text-center text-sm text-quotex-text-muted">
          No custom text blocks. Use "Add text block" to add notes to the document.
        </p>
      ) : (
        <ol className="space-y-3">
          {blocks.map((block, index) => (
            <li key={block.id} className="rounded-lg border border-quotex-border p-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-quotex-text-muted" aria-hidden="true" title="Reorder block">
                  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="size-4">
                    <path d="M1 2h16M1 7h16M1 12h16" />
                  </svg>
                </span>
                <input
                  className={`${inputClass} min-w-0 flex-1`}
                  aria-label={`Text block ${index + 1} title`}
                  value={block.title}
                  disabled={disabled}
                  maxLength={120}
                  onChange={(event) => updateBlock(block.id, { title: event.target.value })}
                />
                <select
                  className={`${selectClass} w-full sm:w-48`}
                  aria-label={`Text block ${index + 1} placement`}
                  value={block.placement}
                  disabled={disabled}
                  onChange={(event) =>
                    updateBlock(block.id, {
                      placement: event.target.value as PrintPresetCustomBlockPlacement,
                    })
                  }
                >
                  {PLACEMENTS.map((placement) => (
                    <option key={placement.value} value={placement.value}>
                      {placement.label}
                    </option>
                  ))}
                </select>
              </div>
              <textarea
                className={`${textareaClass} mt-2 min-h-20`}
                aria-label={`Text block ${index + 1} content`}
                value={block.content}
                disabled={disabled}
                maxLength={2000}
                placeholder="Text to print in this document…"
                onChange={(event) => updateBlock(block.id, { content: event.target.value })}
              />
              <div className="mt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  className={`${btnSecondary} btn-sm min-w-9 border-quotex-text bg-quotex-surface px-2 font-bold text-quotex-text hover:bg-quotex-bg disabled:border-quotex-border disabled:bg-quotex-bg disabled:text-quotex-text-muted`}
                  aria-label={`Move text block ${index + 1} up`}
                  disabled={disabled || index === 0}
                  title={index === 0 ? 'Already first' : undefined}
                  onClick={() => moveBlock(index, -1)}
                >
                  ↑
                </button>
                <button
                  type="button"
                  className={`${btnSecondary} btn-sm min-w-9 border-quotex-text bg-quotex-surface px-2 font-bold text-quotex-text hover:bg-quotex-bg disabled:border-quotex-border disabled:bg-quotex-bg disabled:text-quotex-text-muted`}
                  aria-label={`Move text block ${index + 1} down`}
                  disabled={disabled || index === blocks.length - 1}
                  title={index === blocks.length - 1 ? 'Already last' : undefined}
                  onClick={() => moveBlock(index, 1)}
                >
                  ↓
                </button>
                <button
                  type="button"
                  className={`${btnSecondary} btn-sm min-w-9 gap-1 border-quotex-border bg-quotex-surface px-2 text-quotex-text-muted hover:bg-quotex-error/10 hover:text-quotex-error disabled:border-quotex-border disabled:bg-quotex-bg disabled:text-quotex-text-muted`}
                  aria-label={`Delete text block ${index + 1}`}
                  disabled={disabled}
                  title="Remove block"
                  onClick={() => removeBlock(block.id)}
                >
                  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
                    <path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M10 11v6M14 11v6" />
                  </svg>
                </button>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}