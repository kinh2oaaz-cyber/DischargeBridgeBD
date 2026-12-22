import { useState, type ComponentType } from 'react'
import {
  CalendarClock,
  Check,
  ClipboardCheck,
  HeartPulse,
  Pill,
  ShieldAlert,
  TriangleAlert,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { EmptyState, ErrorState, LoadingState } from './ui/feedback'
import { SectionCard } from './ui/layout'
import { StatusBadge } from './ui/StatusBadge'
import { useToast } from './ui/toast'
import { useAsync } from '../hooks/useAsync'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'

export interface TodayItem {
  id: string
  kind: 'medicine' | 'task' | 'followup' | 'checkin'
  ref_id: string | null
  title: string
  subtitle: string | null
  status: 'done' | 'pending' | 'overdue'
  at: string | null
  slot: string | null
  detail: string | null
}

export interface TodayData {
  date: string
  items: TodayItem[]
  counts: { done: number; pending: number; overdue: number }
  warnings: { id: string; title: string; level: string; status: string }[]
  next_followup: {
    id: string
    date: string
    time: string | null
    purpose: string | null
    doctor: string | null
  } | null
  checkin_done: boolean
}

const ICONS: Record<TodayItem['kind'], ComponentType<{ className?: string }>> = {
  medicine: Pill,
  task: ClipboardCheck,
  followup: CalendarClock,
  checkin: HeartPulse,
}

export function TodayPanel({ patientId }: { patientId: string }) {
  const t = useT()
  const toast = useToast()
  const today = useAsync(() => api.get<TodayData>(`/api/v1/today?patient_id=${patientId}`), [patientId])
  const [busy, setBusy] = useState<string | null>(null)

  const act = async (item: TodayItem) => {
    setBusy(item.id)
    try {
      if (item.kind === 'medicine' && item.ref_id && item.at) {
        await api.post(`/api/v1/medications/${item.ref_id}/logs`, {
          scheduled_for: item.at,
          status: 'taken',
        })
      } else if (item.kind === 'task' && item.ref_id) {
        await api.post(`/api/v1/tasks/${item.ref_id}/status`, { status: 'done' })
      }
      toast.success(t('today.markedDone'))
      today.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <SectionCard title={t('today.title')} description={t('today.body')}>
      {today.loading ? (
        <LoadingState />
      ) : today.error || !today.data ? (
        <ErrorState title={t('common.errorTitle')} message={errorText(today.error)} onRetry={today.reload} retryLabel={t('common.retry')} />
      ) : (
        <div className="space-y-4">
          <p className="text-sm text-ink-soft">
            {t('today.summary', {
              pending: today.data.counts.pending,
              done: today.data.counts.done,
              overdue: today.data.counts.overdue,
            })}
          </p>

          {today.data.warnings.length ? (
            <ul className="space-y-2">
              {today.data.warnings.map((warning) => (
                <li key={warning.id} className="flex flex-wrap items-center justify-between gap-2 rounded-control bg-warning-soft px-3 py-2 text-warning">
                  <span className="flex items-center gap-2 text-sm font-medium">
                    <TriangleAlert className="h-4 w-4" aria-hidden="true" /> {warning.title}
                  </span>
                  <StatusBadge status={warning.level} />
                </li>
              ))}
            </ul>
          ) : null}

          {today.data.next_followup ? (
            <p className="flex items-center gap-2 text-sm text-ink-soft">
              <CalendarClock className="h-4 w-4" aria-hidden="true" />
              {t('today.nextFollowup', {
                date: today.data.next_followup.date,
                purpose: today.data.next_followup.purpose ?? '',
              })}
            </p>
          ) : null}

          {today.data.items.length === 0 ? (
            <EmptyState icon={<ShieldAlert className="h-8 w-8" />} title={t('today.empty')} body={t('today.emptyBody')} />
          ) : (
            <ul className="divide-y divide-line">
              {today.data.items.map((item) => {
                const Icon = ICONS[item.kind] ?? HeartPulse
                return (
                  <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                    <div className="flex min-w-0 items-start gap-3">
                      <span
                        className={`mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full ${
                          item.status === 'done'
                            ? 'bg-success-soft text-success'
                            : item.status === 'overdue'
                              ? 'bg-danger-soft text-danger'
                              : 'bg-primary-soft text-primary-strong'
                        }`}
                        aria-hidden="true"
                      >
                        <Icon className="h-4 w-4" />
                      </span>
                      <div className="min-w-0">
                        <p className={`truncate text-sm font-medium ${item.status === 'done' ? 'text-ink-soft line-through' : 'text-ink'}`}>
                          {item.title}
                        </p>
                        <p className="truncate text-caption text-ink-soft">
                          {[item.slot, item.subtitle, item.at ? item.at.slice(11, 16) : null]
                            .filter(Boolean)
                            .join(' · ')}
                        </p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <StatusBadge status={item.status} />
                      {item.kind === 'checkin' && item.status !== 'done' ? (
                        <Link to="/app/recovery" className="btn btn-secondary min-h-9 px-3">
                          {t('today.record')}
                        </Link>
                      ) : null}
                      {(item.kind === 'medicine' || item.kind === 'task') && item.status !== 'done' ? (
                        <button
                          type="button"
                          className="btn btn-primary min-h-9 px-3"
                          onClick={() => act(item)}
                          disabled={busy === item.id}
                        >
                          <Check className="h-4 w-4" aria-hidden="true" /> {t('today.markDone')}
                        </button>
                      ) : null}
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      )}
    </SectionCard>
  )
}
