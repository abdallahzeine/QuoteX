import type { TemplateField, TemplateFieldId } from '../../../api/printTemplates'
import { inputClass } from '../../../components/ui/classes'
import { panelItem, TextField, Toggle } from './controls'
import type { PanelProps } from './draft'
import { FIELD_GROUPS, LIMITS } from './options'

export function FieldsPanel({ draft, updateDraft }: PanelProps) {
  function change(id: TemplateFieldId, changes: Partial<TemplateField>) {
    updateDraft((current) => ({
      ...current,
      fields: { ...current.fields, [id]: { ...current.fields[id], ...changes } },
    }))
  }

  // A template holds only the fields its document type can print.
  const groups = FIELD_GROUPS.map((group) => ({
    ...group,
    fields: group.fields.filter((field) => field.id in draft.fields),
  })).filter((group) => group.fields.length)

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          label="Document title text"
          value={draft.title}
          maxLength={LIMITS.label}
          onChange={(title) => updateDraft((current) => ({ ...current, title }))}
        />
        <TextField
          label="Number label"
          value={draft.number_label}
          maxLength={LIMITS.label}
          onChange={(number_label) => updateDraft((current) => ({ ...current, number_label }))}
        />
      </div>

      {groups.map((group) => (
        <section key={group.title} aria-label={`${group.title} fields`}>
          <h3 className="mb-2 text-sm font-semibold text-quotex-text">{group.title}</h3>
          <ul className="space-y-2">
            {group.fields.map((field) => {
              const config = draft.fields[field.id]
              return (
                <li key={field.id} className={`${panelItem} flex flex-wrap items-center gap-2`}>
                  <div className="flex min-w-44 flex-1">
                    <Toggle
                      name={field.name}
                      checked={config.visible}
                      onChange={(visible) => change(field.id, { visible })}
                    />
                  </div>
                  {field.labelHint !== null ? (
                    <input
                      className={`${inputClass} w-full sm:w-48`}
                      dir="auto"
                      aria-label={`${field.name} label`}
                      placeholder={field.labelHint}
                      value={config.label ?? ''}
                      maxLength={LIMITS.label}
                      onChange={(event) => change(field.id, { label: event.target.value || null })}
                    />
                  ) : null}
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </div>
  )
}
