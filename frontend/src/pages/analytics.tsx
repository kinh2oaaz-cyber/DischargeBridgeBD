import { useState } from 'react'
import { BarChart3 } from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { EmptyState, ErrorState, LoadingState } from '../components/ui/feedback'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type {
  Adherence as AdherenceData,
  AdminOverview,
  HospitalAnalytics,
  PatientAnalytics,
} from '../types/api'

const RANGES = [
  { value: '7d', days: 7 },
  { value: '30d', days: 30 },
  { value: '90d', days: 90 },
] as const

function Stat({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="card p-4">
      <p className="text-caption text-ink-soft">{label}</p>
      <p className="mt-1 font-display text-3xl font-semibold tabular text-ink">{value}</p>
      {hint ? <p className="mt-0.5 text-caption text-ink-faint">{hint}</p> : null}
    </div>
  )
}

function PatientAnalyticsView() {
  const t = useT()
  const [range, setRange] = useState<string>('30d')
  const days = RANGES.find((item) => item.value === range)?.days ?? 30

  const analytics = useAsync(() => api.get<PatientAnalytics>(`/api/v1/analytics/patient?range=${range}`), [range])
  const adherence = useAsync(() => api.get<AdherenceData>(`/api/v1/medications/adherence?days=${days}`), [days])

  const chart = (adherence.data?.by_day ?? []).slice(-14).map((day) => ({
    date: day.date.slice(5),
    taken: day.taken,
    expected: day.expected,
  }))

  return (
    <div className="space-y-6">
      <div className="flex gap-2" role="group" aria-label={t('analytics.range')}>
        {RANGES.map((item) => (
          <button
            key={item.value}
            type="button"
            aria-pressed={range === item.value}
            onClick={() => setRange(item.value)}
            className={range === item.value ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
          >
            {item.value}
          </button>
        ))}
      </div>

      {analytics.loading ? (
        <LoadingState />
      ) : analytics.error || !analytics.data ? (
        <ErrorState title={t('common.errorTitle')} message={errorText(analytics.error)} onRetry={analytics.reload} retryLabel={t('common.retry')} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label={t('analytics.adherence')} value={`${Math.round(analytics.data.adherence.rate * 100)}%`} hint={`${analytics.data.adherence.taken}/${analytics.data.adherence.expected}`} />
            <Stat label={t('analytics.followupsDone')} value={analytics.data.followups.completed} hint={`${analytics.data.followups.missed} ${t('analytics.missed')}`} />
            <Stat label={t('analytics.tasksDone')} value={analytics.data.tasks.done} hint={`${analytics.data.tasks.pending} ${t('analytics.pending')}`} />
            <Stat label={t('analytics.activity')} value={analytics.data.activity.length} />
          </div>

          <SectionCard title={t('analytics.adherenceChart')} description={t('analytics.adherenceChartBody')}>
            {chart.length ? (
              <div className="h-64 w-full" role="img" aria-label={t('analytics.adherenceChart')}>
                <ResponsiveContainer>
                  <BarChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--color-line)" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 12, fill: 'var(--color-ink-soft)' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: 'var(--color-ink-soft)' }} />
                    <Tooltip
                      contentStyle={{ borderRadius: 12, border: '1px solid var(--color-line)', fontSize: 12 }}
                      formatter={(value, name) => [value, name === 'taken' ? t('analytics.taken') : t('analytics.expected')]}
                    />
                    <Bar dataKey="expected" fill="var(--color-primary-muted)" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="taken" fill="var(--color-primary)" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState icon={<BarChart3 className="h-8 w-8" />} title={t('analytics.noData')} />
            )}
          </SectionCard>

          <SectionCard title={t('analytics.recentActivity')}>
            {analytics.data.activity.length === 0 ? (
              <EmptyState title={t('analytics.noActivity')} />
            ) : (
              <ol className="space-y-0">
                {analytics.data.activity.map((item, index) => (
                  <li key={index} className="flex items-center justify-between gap-3 border-l-2 border-line py-2 pl-4 text-sm">
                    <span className="text-ink">{item.label}</span>
                    <span className="shrink-0 text-caption text-ink-soft">{item.date}</span>
                  </li>
                ))}
              </ol>
            )}
          </SectionCard>
        </>
      )}
    </div>
  )
}

function HospitalAnalyticsView() {
  const t = useT()
  const [range, setRange] = useState<string>('30d')
  const hospital = useAsync(() => api.get<HospitalAnalytics>(`/api/v1/analytics/hospital?range=${range}`), [range])

  return (
    <div className="space-y-6">
      <div className="flex gap-2" role="group" aria-label={t('analytics.range')}>
        {RANGES.map((item) => (
          <button
            key={item.value}
            type="button"
            aria-pressed={range === item.value}
            onClick={() => setRange(item.value)}
            className={range === item.value ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
          >
            {item.value}
          </button>
        ))}
      </div>

      {hospital.loading ? (
        <LoadingState />
      ) : hospital.error || !hospital.data ? (
        <ErrorState title={t('common.errorTitle')} message={errorText(hospital.error)} onRetry={hospital.reload} retryLabel={t('common.retry')} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label={t('analytics.newRecords')} value={hospital.data.discharges.reduce((sum, day) => sum + day.count, 0)} />
            <Stat label={t('analytics.followupCompletion')} value={`${Math.round(hospital.data.followup_completion.rate * 100)}%`} hint={`${hospital.data.followup_completion.completed} / ${hospital.data.followup_completion.missed}`} />
            <Stat label={t('analytics.docsNeedingReview')} value={hospital.data.documentation_gaps.needs_review} />
            <Stat label={t('analytics.missingFields')} value={hospital.data.documentation_gaps.missing_fields_total} />
          </div>

          <SectionCard title={t('analytics.dischargesChart')} description={t('analytics.deidentified')}>
            <div className="h-64 w-full" role="img" aria-label={t('analytics.dischargesChart')}>
              <ResponsiveContainer>
                <AreaChart data={hospital.data.discharges} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-line)" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 12, fill: 'var(--color-ink-soft)' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: 'var(--color-ink-soft)' }} />
                  <Tooltip contentStyle={{ borderRadius: 12, border: '1px solid var(--color-line)', fontSize: 12 }} />
                  <Area type="monotone" dataKey="count" stroke="var(--color-primary)" fill="var(--color-primary-muted)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </SectionCard>

          <SectionCard title={t('analytics.supportActivity')}>
            <div className="grid grid-cols-3 gap-3">
              <Stat label={t('analytics.records')} value={hospital.data.support_activity.records} />
              <Stat label={t('nav.warnings')} value={hospital.data.support_activity.warnings} />
              <Stat label={t('nav.notifications')} value={hospital.data.support_activity.notifications} />
            </div>
          </SectionCard>
        </>
      )}
    </div>
  )
}

function OverviewView() {
  const t = useT()
  const overview = useAsync(() => api.get<AdminOverview>('/api/v1/analytics/overview'), [])
  if (overview.loading) return <LoadingState />
  if (!overview.data) {
    return <ErrorState title={t('common.errorTitle')} message={errorText(overview.error)} onRetry={overview.reload} retryLabel={t('common.retry')} />
  }
  const roles = Object.entries(overview.data.users.by_role).map(([role, count]) => ({ role: t(`role.${role}`), count }))
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label={t('dash.users')} value={overview.data.users.total} />
        <Stat label={t('dash.records')} value={overview.data.records.total} />
        <Stat label={t('dash.needsReview')} value={overview.data.extractions_needing_review} />
        <Stat label={t('dash.unreadNotifications')} value={overview.data.notifications.unread} />
      </div>
      <SectionCard title={t('analytics.usersByRole')}>
        <div className="h-64 w-full" role="img" aria-label={t('analytics.usersByRole')}>
          <ResponsiveContainer>
            <BarChart data={roles} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--color-line)" vertical={false} />
              <XAxis dataKey="role" tick={{ fontSize: 11, fill: 'var(--color-ink-soft)' }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: 'var(--color-ink-soft)' }} />
              <Tooltip contentStyle={{ borderRadius: 12, border: '1px solid var(--color-line)', fontSize: 12 }} />
              <Bar dataKey="count" fill="var(--color-primary)" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </SectionCard>
    </div>
  )
}

export default function Analytics() {
  const t = useT()
  const { user } = useAuth()
  usePageTitle(`${t('nav.analytics')} - DischargeBridge BD`)
  if (!user) return null

  const showPatient = user.role === 'patient' || user.role === 'caregiver'
  const showHospital = user.role === 'professional' || user.role === 'hospital_admin'
  const showOverview = user.role === 'system_admin'

  return (
    <div>
      <PageHeader title={t('nav.analytics')} subtitle={t('analytics.subtitle')} />
      {showPatient ? <PatientAnalyticsView /> : null}
      {showHospital ? <HospitalAnalyticsView /> : null}
      {showOverview ? <OverviewView /> : null}
      {!showPatient && !showHospital && !showOverview ? (
        <EmptyState icon={<BarChart3 className="h-8 w-8" />} title={t('analytics.noData')} />
      ) : null}
    </div>
  )
}
