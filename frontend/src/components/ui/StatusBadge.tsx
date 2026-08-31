type StatusTone = 'neutral' | 'info' | 'success' | 'error'

const toneClasses: Record<StatusTone, string> = {
  neutral: 'bg-quotex-bg text-quotex-text-muted border-quotex-border',
  info: 'bg-primary/10 text-primary border-primary/20',
  success: 'bg-quotex-success/10 text-quotex-success border-quotex-success/20',
  error: 'bg-quotex-error/10 text-quotex-error border-quotex-error/20',
}

type StatusBadgeProps = {
  label: string
  tone?: StatusTone
}

export function StatusBadge({ label, tone = 'neutral' }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium border ${toneClasses[tone]}`}
    >
      {label}
    </span>
  )
}
