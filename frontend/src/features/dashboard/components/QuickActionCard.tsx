import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

type Tone = 'primary' | 'success' | 'secondary' | 'accent'

const TONE: Record<Tone, { card: string; iconWrap: string; icon: string }> = {
  primary: {
    card: 'bg-primary/5 hover:bg-primary/10 border-primary/20',
    iconWrap: 'bg-primary/10 group-hover:bg-primary/20',
    icon: 'text-primary',
  },
  success: {
    card: 'bg-quotex-success/5 hover:bg-quotex-success/10 border-quotex-success/20',
    iconWrap: 'bg-quotex-success/10 group-hover:bg-quotex-success/20',
    icon: 'text-quotex-success',
  },
  secondary: {
    card: 'bg-secondary/5 hover:bg-secondary/10 border-secondary/20',
    iconWrap: 'bg-secondary/10 group-hover:bg-secondary/20',
    icon: 'text-secondary',
  },
  accent: {
    card: 'bg-quotex-accent/5 hover:bg-quotex-accent/10 border-quotex-accent/20',
    iconWrap: 'bg-quotex-accent/10 group-hover:bg-quotex-accent/20',
    icon: 'text-quotex-accent',
  },
}

type QuickActionCardProps = {
  to: string
  title: string
  subtitle: string
  icon: ReactNode
  tone: Tone
}

export function QuickActionCard({ to, title, subtitle, icon, tone }: QuickActionCardProps) {
  const t = TONE[tone]
  return (
    <Link
      to={to}
      className={`group flex items-center space-x-2.5 p-3 border rounded-lg transition-all duration-200 hover:shadow-md min-w-0 ${t.card}`}
    >
      <div className={`p-1.5 rounded-md transition-colors duration-200 shrink-0 ${t.iconWrap}`}>
        <span className={t.icon}>{icon}</span>
      </div>
      <div className="min-w-0">
        <div className="text-sm font-medium text-quotex-text truncate">{title}</div>
        <div className="text-xs text-quotex-text-muted truncate">{subtitle}</div>
      </div>
    </Link>
  )
}
