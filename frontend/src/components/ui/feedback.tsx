import type { ReactNode } from 'react'
import { AlertCircle, Inbox } from 'lucide-react'

export function Spinner({ className = 'h-5 w-5' }: { className?: string }) {
  return (
    <span
      className={`inline-block animate-spin rounded-full border-2 border-primary-muted border-t-primary ${className}`}
      aria-hidden="true"
    />
  )
}

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-12 text-sm text-ink-soft" aria-busy="true" aria-live="polite">
      <Spinner />
      <span>{label}</span>
    </div>
  )
}

export function ErrorState({
  title,
  message,
  onRetry,
  retryLabel = 'Try again',
}: {
  title: string
  message?: string | null
  onRetry?: () => void
  retryLabel?: string
}) {
  return (
    <div className="card card-pad flex flex-col items-start gap-3" role="alert">
      <div className="flex items-center gap-2 text-danger">
        <AlertCircle className="h-5 w-5" aria-hidden="true" />
        <h2 className="text-body font-semibold text-ink">{title}</h2>
      </div>
      {message ? <p className="text-sm text-ink-soft">{message}</p> : null}
      {onRetry ? (
        <button type="button" className="btn btn-secondary" onClick={onRetry}>
          {retryLabel}
        </button>
      ) : null}
    </div>
  )
}

export function EmptyState({
  title,
  body,
  action,
  icon,
}: {
  title: string
  body?: string
  action?: ReactNode
  icon?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-card border border-dashed border-line px-6 py-12 text-center">
      <span className="text-ink-faint" aria-hidden="true">
        {icon ?? <Inbox className="h-8 w-8" />}
      </span>
      <div className="space-y-1">
        <h2 className="text-body font-semibold text-ink">{title}</h2>
        {body ? <p className="mx-auto max-w-md text-sm text-ink-soft">{body}</p> : null}
      </div>
      {action}
    </div>
  )
}

export function InlineNotice({
  tone = 'info',
  children,
}: {
  tone?: 'info' | 'success' | 'warning' | 'danger'
  children: ReactNode
}) {
  const styles = {
    info: 'bg-info-soft text-info',
    success: 'bg-success-soft text-success',
    warning: 'bg-warning-soft text-warning',
    danger: 'bg-danger-soft text-danger',
  }[tone]
  return (
    <div className={`rounded-control px-3 py-2 text-sm ${styles}`} role={tone === 'danger' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}
