import { HeartPulse } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Brand({ to = '/', compact = false }: { to?: string; compact?: boolean }) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5 rounded-control text-ink">
      <span className="grid h-9 w-9 place-items-center rounded-xl bg-primary text-white" aria-hidden="true">
        <HeartPulse className="h-5 w-5" />
      </span>
      {!compact ? (
        <span className="leading-tight">
          <span className="block font-display text-[1.05rem] font-semibold tracking-tight">DischargeBridge</span>
          <span className="block text-[0.68rem] font-medium uppercase tracking-[0.14em] text-ink-soft">
            Bangladesh
          </span>
        </span>
      ) : null}
    </Link>
  )
}
