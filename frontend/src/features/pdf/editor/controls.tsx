import { useId, type ReactNode } from 'react'
import { btnSecondary, inputClass, selectClass } from '../../../components/ui/classes'

const smallButton = `${btnSecondary} btn-sm min-w-9 px-2 aria-disabled:cursor-default aria-disabled:opacity-40`

export const panelItem = 'rounded-lg border border-quotex-border p-3'

export const checkboxClass =
  'checkbox checkbox-primary checkbox-sm checked:bg-primary checked:border-primary'

export function Toggle({
  name,
  label,
  checked,
  onChange,
}: {
  name: string
  /** Accessible name; defaults to "Show <name>". */
  label?: string
  checked: boolean
  onChange: (checked: boolean) => void
}) {
  return (
    <label className="flex min-w-0 flex-1 items-center gap-2 text-sm font-medium text-quotex-text">
      <input
        type="checkbox"
        className={checkboxClass}
        aria-label={label ?? `Show ${name}`}
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="min-w-0 break-words">{name}</span>
    </label>
  )
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: (props: { id: string; 'aria-describedby'?: string }) => ReactNode
}) {
  const id = useId()
  const hintId = `${id}-hint`
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium text-quotex-text">
        {label}
      </label>
      {children({ id, 'aria-describedby': hint ? hintId : undefined })}
      {hint ? (
        <p id={hintId} className="text-xs text-quotex-text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  )
}

export function TextField({
  label,
  hint,
  value,
  maxLength,
  placeholder,
  onChange,
}: {
  label: string
  hint?: string
  value: string
  maxLength: number
  placeholder?: string
  onChange: (value: string) => void
}) {
  return (
    <Field label={label} hint={hint}>
      {(props) => (
        <input
          {...props}
          className={inputClass}
          dir="auto"
          value={value}
          maxLength={maxLength}
          placeholder={placeholder}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </Field>
  )
}

export function SelectField<Value extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: Value
  options: { value: Value; label: string }[]
  onChange: (value: Value) => void
}) {
  return (
    <Field label={label}>
      {(props) => (
        <select
          {...props}
          className={selectClass}
          value={value}
          onChange={(event) => onChange(event.target.value as Value)}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  )
}

/**
 * Uses aria-disabled at the ends of a list so the button keeps keyboard focus
 * when an item arrives there.
 */
export function MoveButtons({
  name,
  first,
  last,
  onMove,
}: {
  name: string
  first: boolean
  last: boolean
  onMove: (offset: -1 | 1) => void
}) {
  return (
    <div className="flex gap-1">
      <button
        type="button"
        className={smallButton}
        aria-label={`Move ${name} up`}
        aria-disabled={first}
        onClick={() => !first && onMove(-1)}
      >
        ↑
      </button>
      <button
        type="button"
        className={smallButton}
        aria-label={`Move ${name} down`}
        aria-disabled={last}
        onClick={() => !last && onMove(1)}
      >
        ↓
      </button>
    </div>
  )
}

export function RemoveButton({
  label,
  disabled,
  onClick,
}: {
  label: string
  disabled?: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      className={`${smallButton} hover:bg-quotex-error/10 hover:text-quotex-error`}
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
    >
      ✕
    </button>
  )
}
