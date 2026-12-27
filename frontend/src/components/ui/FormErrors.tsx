import type { FieldErrors } from '../../shared/apiError'

type FormErrorsProps = {
  errors: FieldErrors
  /** The fields this form shows, with their labels. Their messages appear next
   *  to them; here they are only named, so a long form cannot hide a failure. */
  fields: Record<string, string>
}

export function FormErrors({ errors, fields }: FormErrorsProps) {
  const named = Object.keys(errors).filter((key) => key in fields)
  const rest = Object.entries(errors)
    .filter(([key]) => !(key in fields))
    .flatMap(([, messages]) => messages)
  if (!named.length && !rest.length) return null
  return (
    <div
      role="alert"
      className="mb-4 shrink-0 rounded-lg border border-quotex-error/30 bg-quotex-error/10 p-3 text-sm text-quotex-error break-words"
    >
      {named.length ? <p>Please correct: {named.map((key) => fields[key]).join(', ')}.</p> : null}
      {rest.map((message) => (
        <p key={message}>{message}</p>
      ))}
    </div>
  )
}
