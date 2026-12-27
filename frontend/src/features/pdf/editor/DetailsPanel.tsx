import type { TemplateConfig } from '../../../api/printTemplates'
import { btnSecondary, inputClass, textareaClass } from '../../../components/ui/classes'
import { Field, RemoveButton, TextField } from './controls'
import type { PanelProps } from './draft'
import { LIMITS } from './options'

export function DetailsPanel({ draft, updateDraft }: PanelProps) {
  const signatures = draft.signature_labels

  function change(changes: Partial<TemplateConfig>) {
    updateDraft((current) => ({ ...current, ...changes }))
  }

  function changeDueDays(text: string) {
    const days = Math.trunc(Number(text))
    change({
      due_days:
        text === '' || Number.isNaN(days) ? null : Math.min(LIMITS.dueDays, Math.max(0, days)),
    })
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          label="Currency"
          hint="Shown beside money, for example SAR. Leave empty for none."
          value={draft.currency}
          maxLength={LIMITS.currency}
          onChange={(currency) => change({ currency })}
        />
        <Field label="Due days" hint="Days from the issue date to the due date. Empty for none.">
          {(props) => (
            <input
              {...props}
              type="number"
              min={0}
              max={LIMITS.dueDays}
              step={1}
              className={inputClass}
              value={draft.due_days ?? ''}
              onChange={(event) => changeDueDays(event.target.value)}
            />
          )}
        </Field>
      </div>

      <Field
        label="Terms text"
        hint="Prints after the company's own terms. {days} is replaced with the due days; with due days empty, that line is left out."
      >
        {(props) => (
          <textarea
            {...props}
            className={`${textareaClass} min-h-24`}
            dir="auto"
            value={draft.terms_text}
            maxLength={LIMITS.terms}
            onChange={(event) => change({ terms_text: event.target.value })}
          />
        )}
      </Field>

      <TextField
        label="Footer text"
        hint="Repeats at the bottom of every page."
        value={draft.footer_text}
        maxLength={LIMITS.footer}
        onChange={(footer_text) => change({ footer_text })}
      />
      <TextField
        label="Watermark"
        hint="Large faint text across each page, for example DRAFT."
        value={draft.watermark}
        maxLength={LIMITS.watermark}
        onChange={(watermark) => change({ watermark })}
      />

      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium text-quotex-text">Signature labels</legend>
        {signatures.map((label, index) => (
          // Labels have no id; position is their identity.
          <div key={index} className="flex items-center gap-2">
            <input
              className={inputClass}
              dir="auto"
              aria-label={`Signature label ${index + 1}`}
              value={label}
              maxLength={LIMITS.label}
              onChange={(event) =>
                change({
                  signature_labels: signatures.map((item, i) =>
                    i === index ? event.target.value : item,
                  ),
                })
              }
            />
            <RemoveButton
              label={`Remove signature label ${index + 1}`}
              disabled={signatures.length <= 1}
              onClick={() =>
                change({ signature_labels: signatures.filter((_, i) => i !== index) })
              }
            />
          </div>
        ))}
        <button
          type="button"
          className={`${btnSecondary} btn-sm`}
          disabled={signatures.length >= LIMITS.signatureLabels}
          onClick={() => change({ signature_labels: [...signatures, ''] })}
        >
          Add signature label
        </button>
      </fieldset>
    </div>
  )
}
