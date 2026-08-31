import type { ReactNode } from 'react'

type FormFieldProps = {
  label: string
  htmlFor?: string
  required?: boolean
  error?: string
  hint?: string
  children: ReactNode
  className?: string
}

export function FormField({
  label,
  htmlFor,
  required = false,
  error,
  hint,
  children,
  className = '',
}: FormFieldProps) {
  return (
    <div className={`space-y-2 ${className}`.trim()}>
      <label
        className="block text-sm font-medium text-quotex-text"
        htmlFor={htmlFor}
      >
        {label}
        {required ? <span className="text-error"> *</span> : null}
      </label>
      {children}
      {hint && !error ? (
        <p className="text-xs text-quotex-text-muted">{hint}</p>
      ) : null}
      {error ? (
        <p className="text-sm text-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}
