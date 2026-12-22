import {
  Activity,
  CalendarClock,
  ClipboardCheck,
  FileText,
  HeartPulse,
  Pill,
  ShieldAlert,
  Stethoscope,
} from 'lucide-react'
import { useState, type ComponentType } from 'react'
import { EmptyState, ErrorState, LoadingState } from '../components/ui/feedback'
import { PageHeader, Pagination, SectionCard } from '../components/ui/layout'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { RecoveryOverview, TimelineEvent, TimelinePage } from '../types/api'

const ICONS: Record<string, ComponentType<{ className?: string }>> = {
  discharge: FileText,
  medication: Pill,
  symptom: Activity,
  wound: HeartPulse,
  appointment: CalendarClock,
  task: ClipboardCheck,
  clinical: Stethoscope,
  warning: ShieldAlert,
}

const CATEGORY_KEYS = [
  'discharge',
  'medication',
  'symptom',
  'wound',
  'appointment',
  'task',
  'clinical',
  'warning',
]

const PAGE_SIZE = 20

export default function Timeline() {
  const t = useT()
  usePageTitle(`${t('nav.timeline')} - DischargeBridge BD`)

  const [categories, setCategories] = useState<string[]>([])
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [page, setPage] = useState(1)

  const overview = useAsync(() => api.get<RecoveryOverview>('/api/v1/recovery/overview'), [])
  const timeline = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (categories.length) params.set('categories', categories.join(','))
    if (from) params.set('from', from)
    if (to) params.set('to', to)
    return api.get<TimelinePage>(`/api/v1/recovery/timeline?${params.toString()}`)
  }, [categories.join(','), from, to, page])

  const toggle = (category: string) => {
    setPage(1)
    setCategories((current) =>
      current.includes(category) ? current.filter((item) => item !== category) : [...current, category],
    )
  }

  const label = (event: TimelineEvent): string => {
    const key = `tl.type.${event.type}`
    const translated = t(key, event.details as Record<string, string>)
    return translated === key ? event.title : translated
  }

  return (
    <div className="space-y-6">
      <PageHeader title={t('nav.timeline')} subtitle={t('timeline.subtitle')} />

      <SectionCard title={t('timeline.overviewTitle')} description={t('timeline.overviewBody')}>
        {overview.loading ? (
          <LoadingState />
        ) : overview.error || !overview.data ? (
          <ErrorState title={t('common.errorTitle')} message={errorText(overview.error)} onRetry={overview.reload} retryLabel={t('common.retry')} />
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <div className="rounded-control bg-surface-sunken p-3">
                <p className="text-caption text-ink-soft">{t('timeline.daysSince')}</p>
                <p className="font-display text-2xl font-semibold tabular text-ink">
                  {overview.data.days_since_discharge ?? '–'}
                </p>
              </div>
              <div className="rounded-control bg-surface-sunken p-3">
                <p className="text-caption text-ink-soft">{t('timeline.taskCompletion')}</p>
                <p className="font-display text-2xl font-semibold tabular text-ink">
                  {Math.round(overview.data.tasks.completion * 100)}%
                </p>
                <p className="text-caption text-ink-faint">{t('timeline.taskCompletionNote')}</p>
              </div>
              <div className="rounded-control bg-surface-sunken p-3">
                <p className="text-caption text-ink-soft">{t('timeline.adherence')}</p>
                <p className="font-display text-2xl font-semibold tabular text-ink">
                  {Math.round(overview.data.adherence.rate * 100)}%
                </p>
                <p className="text-caption text-ink-faint">
                  {overview.data.adherence.taken}/{overview.data.adherence.expected} · 7d
                </p>
              </div>
              <div className="rounded-control bg-surface-sunken p-3">
                <p className="text-caption text-ink-soft">{t('timeline.outstanding')}</p>
                <p className="font-display text-2xl font-semibold tabular text-ink">{overview.data.outstanding}</p>
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-semibold text-ink">{t('timeline.milestones')}</h3>
              <ul className="flex flex-wrap gap-2">
                {overview.data.milestones.map((milestone) => (
                  <li
                    key={milestone.key}
                    className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-caption font-medium ${
                      milestone.achieved ? 'bg-success-soft text-success' : 'bg-surface-sunken text-ink-faint'
                    }`}
                    title={milestone.at ?? undefined}
                  >
                    <span aria-hidden="true">{milestone.achieved ? '✓' : '○'}</span>
                    {t(`milestone.${milestone.key}`)}
                  </li>
                ))}
              </ul>
            </div>

            {overview.data.upcoming_followups.length ? (
              <div>
                <h3 className="mb-2 text-sm font-semibold text-ink">{t('timeline.upcoming')}</h3>
                <ul className="space-y-1 text-sm text-ink-soft">
                  {overview.data.upcoming_followups.map((appointment) => (
                    <li key={appointment.id}>
                      {appointment.date}
                      {appointment.time ? ` · ${appointment.time.slice(0, 5)}` : ''} · {appointment.purpose ?? t('dash.followup')}
                      {appointment.doctor ? ` · ${appointment.doctor}` : ''}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        )}
      </SectionCard>

      <SectionCard title={t('timeline.title')} description={t('timeline.body')}>
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2" role="group" aria-label={t('timeline.filters')}>
            <button
              type="button"
              aria-pressed={categories.length === 0}
              onClick={() => {
                setCategories([])
                setPage(1)
              }}
              className={categories.length === 0 ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
            >
              {t('common.all')}
            </button>
            {CATEGORY_KEYS.map((category) => (
              <button
                key={category}
                type="button"
                aria-pressed={categories.includes(category)}
                onClick={() => toggle(category)}
                className={categories.includes(category) ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
              >
                {t(`tl.category.${category}`)}
              </button>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm">
              <span className="label">{t('timeline.from')}</span>
              <input type="date" className="input" value={from} onChange={(event) => { setFrom(event.target.value); setPage(1) }} />
            </label>
            <label className="text-sm">
              <span className="label">{t('timeline.to')}</span>
              <input type="date" className="input" value={to} onChange={(event) => { setTo(event.target.value); setPage(1) }} />
            </label>
          </div>

          {timeline.loading ? (
            <LoadingState />
          ) : timeline.error ? (
            <ErrorState title={t('common.errorTitle')} message={errorText(timeline.error)} onRetry={timeline.reload} retryLabel={t('common.retry')} />
          ) : !timeline.data?.items.length ? (
            <EmptyState icon={<CalendarClock className="h-8 w-8" />} title={t('timeline.empty')} body={t('timeline.emptyBody')} />
          ) : (
            <>
              <ol className="relative space-y-0 border-l border-line pl-5">
                {timeline.data.items.map((event) => {
                  const Icon = ICONS[event.category] ?? Activity
                  return (
                    <li key={event.id} className="relative py-3">
                      <span className="absolute -left-[31px] grid h-6 w-6 place-items-center rounded-full border border-line bg-surface text-primary" aria-hidden="true">
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-medium text-ink">{label(event)}</p>
                          {event.description ? <p className="mt-0.5 text-sm text-ink-soft">{event.description}</p> : null}
                          <p className="mt-1 flex flex-wrap items-center gap-2 text-caption text-ink-faint">
                            <span>{event.at.slice(0, 16).replace('T', ' ')}</span>
                            <span>·</span>
                            <span>{t(`tl.source.${event.source}`)}</span>
                          </p>
                        </div>
                        {event.status ? <StatusBadge status={event.status} /> : null}
                      </div>
                    </li>
                  )
                })}
              </ol>
              <Pagination page={page} pageSize={PAGE_SIZE} total={timeline.data.total} onPage={setPage} />
            </>
          )}
        </div>
      </SectionCard>
    </div>
  )
}
