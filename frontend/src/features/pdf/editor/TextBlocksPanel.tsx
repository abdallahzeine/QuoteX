import type { TemplateBlock } from '../../../api/printTemplates'
import { btnSecondary, textareaClass } from '../../../components/ui/classes'
import { Field, MoveButtons, panelItem, RemoveButton, SelectField, TextField } from './controls'
import { newId, swapped, type PanelProps } from './draft'
import { LIMITS, PLACEMENTS, QUOTE_ONLY } from './options'

/** The order the document prints them in. */
function inPrintOrder(blocks: TemplateBlock[]) {
  const rank = (block: TemplateBlock) => block.order ?? Number.MAX_SAFE_INTEGER
  return [...blocks].sort((left, right) => rank(left) - rank(right))
}

export function TextBlocksPanel({ draft, updateDraft }: PanelProps) {
  const blocks = inPrintOrder(draft.custom_blocks)
  const placements = PLACEMENTS.filter(
    ({ value }) => draft.document_type === 'quote' || !QUOTE_ONLY.has(value),
  )

  function setBlocks(update: (current: TemplateBlock[]) => TemplateBlock[]) {
    updateDraft((current) => ({
      ...current,
      custom_blocks: update(inPrintOrder(current.custom_blocks)),
    }))
  }

  function change(id: string, changes: Partial<TemplateBlock>) {
    setBlocks((current) =>
      current.map((block) => (block.id === id ? { ...block, ...changes } : block)),
    )
  }

  function add() {
    setBlocks((current) => [
      ...current,
      {
        id: newId('block', current),
        placement: 'items_after',
        title: 'Note',
        content: '',
        order: Math.max(-1, ...current.map((block) => block.order ?? 0)) + 1,
      },
    ])
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-quotex-text-muted">
          Your own text, such as notes or bank details. Up to {LIMITS.blocks} blocks.
        </p>
        <button
          type="button"
          className={`${btnSecondary} btn-sm`}
          disabled={blocks.length >= LIMITS.blocks}
          onClick={add}
        >
          Add text block
        </button>
      </div>

      {blocks.length === 0 ? (
        <p className="rounded-lg border border-dashed border-quotex-border px-4 py-6 text-center text-sm text-quotex-text-muted">
          No text blocks yet.
        </p>
      ) : (
        <ol className="space-y-3">
          {blocks.map((block, index) => {
            const name = `text block ${index + 1}`
            return (
              <li key={block.id} className={`${panelItem} space-y-2`} aria-label={name}>
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-quotex-text">Text block {index + 1}</h3>
                  <div className="flex gap-1">
                    <MoveButtons
                      name={name}
                      first={index === 0}
                      last={index === blocks.length - 1}
                      onMove={(offset) =>
                        // Renumber so `order` matches the list on screen.
                        setBlocks((current) =>
                          swapped(current, index, index + offset).map((item, order) => ({
                            ...item,
                            order,
                          })),
                        )
                      }
                    />
                    <RemoveButton
                      label={`Remove ${name}`}
                      onClick={() =>
                        setBlocks((current) => current.filter((item) => item.id !== block.id))
                      }
                    />
                  </div>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <TextField
                    label={`Title of ${name}`}
                    value={block.title}
                    maxLength={LIMITS.blockTitle}
                    onChange={(title) => change(block.id, { title })}
                  />
                  <SelectField
                    label={`Place of ${name}`}
                    value={block.placement}
                    options={placements}
                    onChange={(placement) => change(block.id, { placement })}
                  />
                </div>
                <Field label={`Text of ${name}`}>
                  {(props) => (
                    <textarea
                      {...props}
                      className={`${textareaClass} min-h-20`}
                      dir="auto"
                      value={block.content}
                      maxLength={LIMITS.blockContent}
                      onChange={(event) => change(block.id, { content: event.target.value })}
                    />
                  )}
                </Field>
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
