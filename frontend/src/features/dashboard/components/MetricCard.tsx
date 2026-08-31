import type { ReactNode } from 'react'

type Tone = 'primary' | 'success' | 'secondary' | 'accent'

const TONE: Record<
  Tone,
  { card: string; wash: string; iconWrap: string; icon: string }
> = {
  primary: {
    card: 'from-primary/5 to-primary/10 border-primary/20',
    wash: 'from-primary/5',
    iconWrap: 'bg-primary/10 group-hover:bg-primary/20',
    icon: 'text-primary',
  },
  success: {
    card: 'from-quotex-success/5 to-quotex-success/10 border-quotex-success/20',
    wash: 'from-quotex-success/5',
    iconWrap: 'bg-quotex-success/10 group-hover:bg-quotex-success/20',
    icon: 'text-quotex-success',
  },
  secondary: {
    card: 'from-secondary/5 to-secondary/10 border-secondary/20',
    wash: 'from-secondary/5',
    iconWrap: 'bg-secondary/10 group-hover:bg-secondary/20',
    icon: 'text-secondary',
  },
  accent: {
    card: 'from-quotex-accent/5 to-quotex-accent/10 border-quotex-accent/20',
    wash: 'from-quotex-accent/5',
    iconWrap: 'bg-quotex-accent/10 group-hover:bg-quotex-accent/20',
    icon: 'text-quotex-accent',
  },
}

type MetricCardProps = {
  label: string
  value: ReactNode
  hint: ReactNode
  icon: ReactNode
  tone: Tone
}

export function MetricCard({ label, value, hint, icon, tone }: MetricCardProps) {
  const t = TONE[tone]
  return (
    <div
      className={`group relative overflow-hidden bg-gradient-to-br ${t.card} border rounded-xl shadow-lg hover:shadow-xl transition-all duration-300 hover:-translate-y-1`}
    >
      <div
        className={`absolute inset-0 bg-gradient-to-br ${t.wash} to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300`}
      />
      <div className="relative p-4">
        <div className="flex items-center justify-between gap-2 min-w-0">
          <div className="space-y-1 min-w-0">
            <p className="text-xs font-medium text-quotex-text-muted uppercase tracking-wide">
              {label}
            </p>
            <p className="text-2xl font-bold text-quotex-text break-words">{value}</p>
            {hint}
          </div>
          <div className={`p-2.5 rounded-lg transition-colors duration-300 shrink-0 ${t.iconWrap}`}>
            <span className={t.icon}>{icon}</span>
          </div>
        </div>
      </div>
    </div>
  )
}
