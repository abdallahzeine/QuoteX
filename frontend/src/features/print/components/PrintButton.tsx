import { btnPrimary } from '../../../components/ui/classes'

type PrintButtonProps = {
  disabled?: boolean
  loading?: boolean
  onClick: () => void
}

export function PrintButton({ disabled = false, loading = false, onClick }: PrintButtonProps) {
  const isDisabled = disabled || loading

  return (
    <button
      type="button"
      className={btnPrimary}
      disabled={isDisabled}
      aria-label="Print"
      onClick={onClick}
    >
      {loading ? <span className="loading loading-spinner loading-sm" aria-hidden /> : null}
      <span>Print</span>
    </button>
  )
}
