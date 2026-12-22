import { useEffect, useState } from 'react'
import {
  ArrowRight,
  CalendarClock,
  ClipboardCheck,
  FileText,
  Pill,
  ScanLine,
  ShieldCheck,
  Users,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { TodayPanel } from '../components/TodayPanel'
import { EmptyState, ErrorState, LoadingState } from '../components/ui/feedback'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useLocale, useT } from '../i18n'
import { api } from '../services/api'
import type {
  AdminOverview,
  CareTask,
  Consent,
  FollowUp,
  HospitalAnalytics,
  Page,
  PatientAnalytics,
  RecordSummaryItem,
  ScheduleSlot,
  WarningEvent,
} from '../types/api'

const today = () => new Date().toISOString().slice(0, 10)

function Stat({ label, value, tone = 'default' }: { label: string; value: string | number; tone?: 'default' | 'warning' | 'danger' | 'success' }) {
  const colors = {
    default: 'text-ink',
    warning: 'text-warning',
    danger: 'text-danger',
    success: 'text-success',
  }[tone]
  return (
    <div className="card p-4">
      <p className="text-caption text-ink-soft">{label}</p>
      <p className={`mt-1 font-display text-3xl font-semibold tabular ${colors}`}>{value}</p>
    </div>
  )
}

function PatientDashboard({ patientId }: { patientId: string }) {
  const t = useT()
  const analytics = useAsync(
    () => api.get<PatientAnalytics>(`/api/v1/analytics/patient?range=7d&patient_id=${patientId}`),
    [patientId],
  )
  const slots = useAsync(
    () => api.get<ScheduleSlot[]>(`/api/v1/medications/schedule?date=${today()}&patient_id=${patientId}`),
    [patientId],
  )
  const followups = useAsync(
    () => api.get<Page<FollowUp>>(`/api/v1/followups?status=scheduled&page_size=4&patient_id=${patientId}`),
    [patientId],
  )
  const tasks = useAsync(
    () => api.get<Page<CareTask>>(`/api/v1/tasks?status=pending&page_size=4&patient_id=${patientId}`),
    [patientId],
  )
  const warnings = useAsync(
    () => api.get<Page<WarningEvent>>(`/api/v1/warnings?status=open&page_size=4&patient_id=${patientId}`),
    [patientId],
  )

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard
          title={t('dash.todayMeds')}
          description={t('dash.todayMedsBody')}
          actions={
            <Link to="/app/medications" className="btn btn-ghost min-h-9">
              {t('common.viewAll')}
            </Link>
          }
        >
          {slots.loading ? (
            <LoadingState />
          ) : slots.error ? (
            <ErrorState title={t('common.errorTitle')} onRetry={slots.reload} retryLabel={t('common.retry')} />
          ) : !slots.data?.length ? (
            <EmptyState icon={<Pill className="h-8 w-8" />} title={t('dash.noMeds')} body={t('dash.noMedsBody')} />
          ) : (
            <ul className="divide-y divide-line">
              {slots.data.map((slot, index) => (
                <li key={`${slot.order_id}-${slot.slot_time}-${index}`} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">{slot.name}</p>
                    <p className="text-caption text-ink-soft">
                      {slot.slot_time} · {slot.slot_label} {slot.dosage_text ? `· ${slot.dosage_text}` : ''}
                    </p>
                  </div>
                  {slot.log ? <StatusBadge status={slot.log.status} /> : <span className="badge badge-neutral">{t('dash.due')}</span>}
                </li>
              ))}
            </ul>
          )}
          {analytics.data ? (
            <p className="mt-3 border-t border-line pt-2 text-caption text-ink-soft">
              {t('dash.adherence')}:{' '}
              <span className="font-semibold tabular text-ink">
                {Math.round(analytics.data.adherence.rate * 100)}%
              </span>
            </p>
          ) : null}
        </SectionCard>

        <SectionCard
          title={t('dash.upcomingFollowups')}
          actions={
            <Link to="/app/followups" className="btn btn-ghost min-h-9">
              {t('common.viewAll')}
            </Link>
          }
        >
          {followups.loading ? (
            <LoadingState />
          ) : !followups.data?.items.length ? (
            <EmptyState icon={<CalendarClock className="h-8 w-8" />} title={t('dash.noFollowups')} />
          ) : (
            <ul className="divide-y divide-line">
              {followups.data.items.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">{item.purpose || item.hospital_name || t('dash.followup')}</p>
                    <p className="text-caption text-ink-soft">
                      {item.scheduled_date}
                      {item.scheduled_time ? ` · ${item.scheduled_time.slice(0, 5)}` : ''}
                      {item.doctor_name ? ` · ${item.doctor_name}` : ''}
                    </p>
                  </div>
                  <StatusBadge status={item.status} />
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title={t('dash.pendingTasks')} actions={<Link to="/app/tasks" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
          {tasks.loading ? (
            <LoadingState />
          ) : !tasks.data?.items.length ? (
            <EmptyState icon={<ClipboardCheck className="h-8 w-8" />} title={t('dash.noTasks')} />
          ) : (
            <ul className="divide-y divide-line">
              {tasks.data.items.map((task) => (
                <li key={task.id} className="flex items-center justify-between gap-3 py-2.5">
                  <p className="truncate text-sm text-ink">{task.title}</p>
                  {task.due_date ? <span className="shrink-0 text-caption text-ink-soft">{task.due_date}</span> : null}
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title={t('dash.openWarnings')} actions={<Link to="/app/warnings" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
          {warnings.loading ? (
            <LoadingState />
          ) : !warnings.data?.items.length ? (
            <EmptyState icon={<ShieldCheck className="h-8 w-8" />} title={t('dash.noWarnings')} />
          ) : (
            <ul className="divide-y divide-line">
              {warnings.data.items.map((event) => (
                <li key={event.id} className="flex items-center justify-between gap-3 py-2.5">
                  <p className="truncate text-sm text-ink">{event.title}</p>
                  <StatusBadge status={event.level} />
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>
    </div>
  )
}

function CaregiverDashboard() {
  const t = useT()
  const consents = useAsync(() => api.get<Consent[]>('/api/v1/consents?direction=incoming'), [])
  const records = useAsync(() => api.get<Page<RecordSummaryItem>>('/api/v1/discharges?page_size=5'), [])
  const warnings = useAsync(() => api.get<Page<WarningEvent>>('/api/v1/warnings?status=open&page_size=5'), [])

  const active = (consents.data ?? []).filter((consent) => consent.status === 'active')

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label={t('dash.activeConsents')} value={active.length} />
        <Stat label={t('dash.records')} value={records.data?.total ?? '…'} />
        <Stat label={t('dash.openWarnings')} value={warnings.data?.total ?? '…'} tone={(warnings.data?.total ?? 0) > 0 ? 'warning' : 'default'} />
      </div>

      <SectionCard title={t('dash.peopleYouCareFor')} actions={<Link to="/app/caregivers" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
        {consents.loading ? (
          <LoadingState />
        ) : !active.length ? (
          <EmptyState icon={<Users className="h-8 w-8" />} title={t('dash.noConsents')} body={t('dash.noConsentsBody')} />
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2">
            {active.map((consent) => (
              <li key={consent.id} className="rounded-control border border-line p-3">
                <p className="text-sm font-medium text-ink">{consent.patient.full_name}</p>
                <p className="mt-1 text-caption text-ink-soft">{consent.scopes.join(' · ')}</p>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      <SectionCard title={t('dash.recentRecords')} actions={<Link to="/app/records" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
        {!records.data?.items.length ? (
          <EmptyState icon={<FileText className="h-8 w-8" />} title={t('records.empty')} />
        ) : (
          <ul className="divide-y divide-line">
            {records.data.items.map((record) => (
              <li key={record.id} className="flex items-center justify-between gap-3 py-2.5">
                <Link to={`/app/records/${record.id}`} className="truncate text-sm font-medium text-primary hover:underline">
                  {record.title || t('records.untitled')}
                </Link>
                <StatusBadge status={record.status} />
              </li>
            ))}
          </ul>
        )}
      </SectionCard>
    </div>
  )
}

function ProfessionalDashboard() {
  const t = useT()
  const hospital = useAsync(() => api.get<HospitalAnalytics>('/api/v1/analytics/hospital?range=30d'), [])
  const records = useAsync(() => api.get<Page<RecordSummaryItem>>('/api/v1/discharges?page_size=6'), [])

  return (
    <div className="space-y-6">
      {hospital.data ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label={t('dash.newRecords')} value={hospital.data.discharges.reduce((sum, day) => sum + day.count, 0)} />
          <Stat label={t('dash.followupCompletion')} value={`${Math.round(hospital.data.followup_completion.rate * 100)}%`} />
          <Stat label={t('dash.needsReview')} value={hospital.data.documentation_gaps.needs_review} tone="warning" />
          <Stat label={t('dash.warnings')} value={hospital.data.support_activity.warnings} />
        </div>
      ) : hospital.loading ? (
        <LoadingState />
      ) : (
        <ErrorState title={t('common.errorTitle')} message={t('dash.analyticsUnavailable')} onRetry={hospital.reload} retryLabel={t('common.retry')} />
      )}

      <SectionCard title={t('dash.patientsFromHospital')} actions={<Link to="/app/records" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
        {records.loading ? (
          <LoadingState />
        ) : !records.data?.items.length ? (
          <EmptyState icon={<FileText className="h-8 w-8" />} title={t('records.empty')} body={t('records.emptyBody')} />
        ) : (
          <ul className="divide-y divide-line">
            {records.data.items.map((record) => (
              <li key={record.id} className="flex items-center justify-between gap-3 py-2.5">
                <Link to={`/app/records/${record.id}`} className="truncate text-sm font-medium text-primary hover:underline">
                  {record.title || t('records.untitled')}
                </Link>
                <span className="flex items-center gap-2">
                  <span className="hidden text-caption text-ink-soft sm:inline">{record.discharged_on ?? ''}</span>
                  <StatusBadge status={record.status} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>
    </div>
  )
}

function AdminDashboard() {
  const t = useT()
  const overview = useAsync(() => api.get<AdminOverview>('/api/v1/analytics/overview'), [])
  return (
    <div className="space-y-6">
      {overview.loading ? (
        <LoadingState />
      ) : overview.data ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label={t('dash.users')} value={overview.data.users.total} />
            <Stat label={t('dash.records')} value={overview.data.records.total} />
            <Stat label={t('dash.needsReview')} value={overview.data.extractions_needing_review} tone="warning" />
            <Stat label={t('dash.unreadNotifications')} value={overview.data.notifications.unread} />
          </div>
          <SectionCard title={t('admin.title')} description={t('admin.dashboardBody')}>
            <Link to="/app/admin" className="btn btn-primary">
              {t('admin.open')} <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </SectionCard>
        </>
      ) : (
        <ErrorState title={t('common.errorTitle')} message={t('common.errorBody')} onRetry={overview.reload} retryLabel={t('common.retry')} />
      )}
    </div>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const t = useT()
  const { locale } = useLocale()
  usePageTitle(`${t('nav.dashboard')} - DischargeBridge BD`)
  const [primaryPatient, setPrimaryPatient] = useState<string | null>(null)

  // Caregivers: the first patient who granted consent becomes the dashboard focus.
  useEffect(() => {
    if (!user || user.role !== 'caregiver') return
    let cancelled = false
    api
      .get<Consent[]>('/api/v1/consents?direction=incoming')
      .then((consents) => {
        const active = consents.find((consent) => consent.status === 'active')
        if (!cancelled) setPrimaryPatient(active?.patient.id ?? null)
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [user])

  if (!user) return null

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={t(`role.${user.role}`)}
        title={t('dash.hello', { name: user.full_name.split(' ')[0] })}
        subtitle={t('dash.subtitle')}
        actions={
          user.role === 'patient' || user.role === 'caregiver' ? (
            <Link to="/app/records" className="btn btn-primary">
              <FileText className="h-4 w-4" aria-hidden="true" /> {t('records.add')}
            </Link>
          ) : undefined
        }
      />

      {user.role === 'patient' || user.role === 'caregiver' ? (
        <div className="space-y-3">
          <p className="text-sm font-medium text-ink-soft">
            {new Date().toLocaleDateString(locale === 'bn' ? 'bn-BD' : 'en-GB', {
              weekday: 'long',
              day: 'numeric',
              month: 'long',
            })}
          </p>
          <div className="flex flex-wrap gap-2">
            <Link to="/app/scan" className="btn btn-primary">
              <ScanLine className="h-4 w-4" aria-hidden="true" /> {t('scan.cta')}
            </Link>
            <Link to="/app/recovery" className="btn btn-secondary">
              {t('dash.quickCheckin')}
            </Link>
            <Link to="/app/medications" className="btn btn-secondary">
              {t('dash.quickMeds')}
            </Link>
            <Link to="/app/assistant" className="btn btn-secondary">
              {t('dash.quickAsk')}
            </Link>
            <Link to="/app/caregivers" className="btn btn-secondary">
              {t('dash.quickFamily')}
            </Link>
            <Link to="/app/emergency-card" className="btn btn-secondary">
              {t('dash.quickEmergency')}
            </Link>
          </div>
        </div>
      ) : null}

      {user.role === 'patient' ? <TodayPanel patientId={user.id} /> : null}
      {user.role === 'caregiver' ? (
        <>
          {primaryPatient ? <PatientDashboard patientId={primaryPatient} /> : null}
          <CaregiverDashboard />
        </>
      ) : null}
      {user.role === 'professional' ? <ProfessionalDashboard /> : null}
      {user.role === 'hospital_admin' || user.role === 'system_admin' ? <AdminDashboard /> : null}
    </div>
  )
}

