/** Says so when a picker shows only the first matches. */
export function TruncatedNote({ shown, total }: { shown: number; total: number }) {
  if (total <= shown) return null
  return (
    <p role="status" className="py-2 text-center text-sm text-quotex-text-muted">
      Showing the first {shown} of {total}. Type to narrow down.
    </p>
  )
}
