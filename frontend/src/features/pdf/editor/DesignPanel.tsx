import { useState } from 'react'
import type { TemplateStyle } from '../../../api/printTemplates'
import { PDF_THEMES } from '../../../components/pdf/themes'
import { btnSecondary, inputClass } from '../../../components/ui/classes'
import { checkboxClass, Field, SelectField } from './controls'
import type { PanelProps } from './draft'
import { STYLE_CHOICES, THEMES } from './options'

const HEX_COLOR = /^#?([0-9a-f]{6})$/i

function AccentColor({
  value,
  themeColor,
  onChange,
}: {
  value: string | null
  themeColor: string
  onChange: (value: string | null) => void
}) {
  // What is typed may be half a colour; the draft only takes whole ones.
  const [text, setText] = useState(value ?? '')
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    setSeen(value)
    setText(value ?? '')
  }
  const invalid = text !== '' && !HEX_COLOR.test(text.trim())

  function type(next: string) {
    setText(next)
    const match = HEX_COLOR.exec(next.trim())
    if (match) onChange(`#${match[1].toLowerCase()}`)
    else if (next === '') onChange(null)
  }

  return (
    <div className="space-y-1">
      <Field label="Accent colour" hint={value ? undefined : 'Using the theme colour.'}>
        {(props) => (
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="color"
              className="h-10 w-12 cursor-pointer rounded border border-quotex-border bg-quotex-bg p-1"
              aria-label="Pick accent colour"
              value={value ?? themeColor}
              onChange={(event) => onChange(event.target.value)}
            />
            <div className="w-32">
              <input
                {...props}
                className={`${inputClass} font-mono`}
                value={text}
                maxLength={7}
                placeholder="#rrggbb"
                aria-invalid={invalid}
                spellCheck={false}
                onChange={(event) => type(event.target.value)}
              />
            </div>
            <button
              type="button"
              className={`${btnSecondary} btn-sm`}
              disabled={value === null && text === ''}
              onClick={() => {
                setText('')
                onChange(null)
              }}
            >
              Use theme colour
            </button>
          </div>
        )}
      </Field>
      {invalid ? (
        <p className="text-xs text-quotex-error">
          Enter a colour as #rrggbb. Until then the previous choice is used.
        </p>
      ) : null}
    </div>
  )
}

export function DesignPanel({ draft, updateDraft }: PanelProps) {
  const style = draft.style

  function change(changes: Partial<TemplateStyle>) {
    updateDraft((current) => ({ ...current, style: { ...current.style, ...changes } }))
  }

  return (
    <div className="space-y-4">
      <fieldset>
        <legend className="mb-2 text-sm font-medium text-quotex-text">Theme</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {THEMES.map((item) => (
            <label key={item.value} className="cursor-pointer">
              <input
                type="radio"
                name="pdf-theme"
                className="peer sr-only"
                checked={style.theme === item.value}
                onChange={() => change({ theme: item.value })}
              />
              <span className="flex items-center gap-2 rounded-lg border border-quotex-border p-2 text-sm text-quotex-text peer-checked:border-primary peer-checked:ring-2 peer-checked:ring-primary peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-primary">
                <span
                  className="flex h-6 w-8 shrink-0 overflow-hidden rounded border border-quotex-border"
                  aria-hidden
                >
                  <span
                    className="flex-1"
                    style={{ backgroundColor: PDF_THEMES[item.value].colors.primary }}
                  />
                  <span
                    className="flex-1"
                    style={{ backgroundColor: PDF_THEMES[item.value].colors.accent }}
                  />
                </span>
                <span className="min-w-0 truncate">{item.label}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <AccentColor
        value={style.accent_color}
        themeColor={PDF_THEMES[style.theme].colors.primary}
        onChange={(accent_color) => change({ accent_color })}
      />

      <div className="grid gap-3 sm:grid-cols-2">
        <SelectField
          label="Font"
          value={style.font}
          options={STYLE_CHOICES.font}
          onChange={(font) => change({ font })}
        />
        <SelectField
          label="Page size"
          value={style.page_size}
          options={STYLE_CHOICES.page_size}
          onChange={(page_size) => change({ page_size })}
        />
        <SelectField
          label="Density"
          value={style.density}
          options={STYLE_CHOICES.density}
          onChange={(density) => change({ density })}
        />
        <SelectField
          label="Table style"
          value={style.table_style}
          options={STYLE_CHOICES.table_style}
          onChange={(table_style) => change({ table_style })}
        />
        <SelectField
          label="Header layout"
          value={style.header_layout}
          options={STYLE_CHOICES.header_layout}
          onChange={(header_layout) => change({ header_layout })}
        />
        <SelectField
          label="Logo size"
          value={style.logo_size}
          options={STYLE_CHOICES.logo_size}
          onChange={(logo_size) => change({ logo_size })}
        />
      </div>

      <label className="flex items-center gap-2 text-sm text-quotex-text">
        <input
          type="checkbox"
          className={checkboxClass}
          checked={style.running_header}
          onChange={(event) => change({ running_header: event.target.checked })}
        />
        Running header on page 2 and later
      </label>
    </div>
  )
}
