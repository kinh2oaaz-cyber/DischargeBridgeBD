import { useState } from 'react'
import { PhoneCall, ShieldAlert, Stethoscope, TriangleAlert } from 'lucide-react'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, Select, Textarea, TextInput } from '../components/ui/form'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useLocalized, useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { EmergencyGuidance, Page, WarningEvaluation, WarningEvent, WarningLevel } from '../types/api'

const LEVELS: WarningLevel[] = ['info', 'contact_professional', 'urgent_medical_evaluation', 'emergency']

export default function Warnings() {
  const t = useT()
  const localized = useLocalized()
  const toast = useToast()
  usePageTitle(`${t('nav.warnings')} - DischargeBridge BD`)

  const [symptoms, setSymptoms] = useState('')
  const [checking, setChecking] = useState(false)
  const [result, setResult] = useState<WarningEvaluation | null>(null)
  const [checkError, setCheckError] = useState<string | null>(null)

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [level, setLevel] = useState<WarningLevel>('info')
  const [saving, setSaving] = useState(false)

  const guidance = useAsync(() => api.get<EmergencyGuidance>('/api/v1/emergency-guidance'), [])
  const events = useAsync(() => api.get<Page<WarningEvent>>('/api/v1/warnings?page_size=20'), [])

  const check = async () => {
    if (!symptoms.trim()) return
    setChecking(true)
    setCheckError(null)
    setResult(null)
    try {
      setResult(await api.post<WarningEvaluation>('/api/v1/warnings/evaluate', { text: symptoms.trim() }))
    } catch (err) {
      setCheckError(errorText(err))
    } finally {
      setChecking(false)
    }
  }

  const record = async () => {
    if (!title.trim()) return
    setSaving(true)
    try {
      await api.post('/api/v1/warnings', {
        title: title.trim(),
        description: description.trim() || undefined,
        level,
      })
      toast.success(t('warn.recorded'))
      setTitle('')
      setDescription('')
      setLevel('info')
      events.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setSaving(false)
    }
  }

  const changeStatus = async (event: WarningEvent, action: 'acknowledge' | 'resolve') => {
    try {
      await api.post(`/api/v1/warnings/${event.id}/${action}`, action === 'resolve' ? { notes: undefined } : undefined)
      events.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title={t('nav.warnings')} subtitle={t('warn.subtitle')} />

      <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
        <SectionCard title={t('warn.checkerTitle')} description={t('warn.checkerBody')}>
          <div className="space-y-3">
            <Field label={t('warn.describe')}>
              {(props) => (
                <Textarea
                  {...props}
                  rows={4}
                  value={symptoms}
                  onChange={(event) => setSymptoms(event.target.value)}
                  placeholder={t('warn.placeholder')}
                />
              )}
            </Field>
            <button type="button" className="btn btn-primary" onClick={check} disabled={checking || !symptoms.trim()}>
              <Stethoscope className="h-4 w-4" aria-hidden="true" />
              {checking ? t('common.loading') : t('warn.check')}
            </button>

            {checkError ? <InlineNotice tone="danger">{checkError}</InlineNotice> : null}

            {result ? (
              <div className="space-y-3" aria-live="polite">
                {result.emergency ? (
                  <a href="tel:999" className="flex items-center gap-3 rounded-control bg-danger px-4 py-3 font-semibold text-white">
                    <PhoneCall className="h-5 w-5" aria-hidden="true" /> {t('warn.callNow')}
                  </a>
                ) : null}
                {result.unreviewed ? <InlineNotice tone="warning">{t('warn.unreviewed')}</InlineNotice> : null}
                {result.matches.length === 0 ? (
                  <InlineNotice tone="info">{t('warn.noMatch')}</InlineNotice>
                ) : (
                  <ul className="space-y-2">
                    {result.matches.map((match) => (
                      <li key={match.code} className="rounded-control border border-line p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="text-sm font-semibold text-ink">{localized(match.title_en, match.title_bn)}</p>
                          <StatusBadge status={match.level} />
                        </div>
                        <p className="mt-1 text-sm text-ink-soft">{localized(match.action_en, match.action_bn)}</p>
                        {match.description_en || match.description_bn ? (
                          <p className="mt-1 text-caption text-ink-faint">
                            <span className="font-medium">{t('warn.why')}: </span>
                            {localized(match.description_en, match.description_bn)}
                          </p>
                        ) : null}
                        {match.source_reference ? (
                          <p className="mt-1 text-caption text-ink-faint">{match.source_reference}</p>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                )}
                <p className="rounded-control bg-surface-sunken p-3 text-caption text-ink-soft">{result.disclaimer}</p>
              </div>
            ) : null}
          </div>
        </SectionCard>

        <div className="space-y-4">
          <a href="tel:999" className="card flex items-center justify-between gap-3 bg-danger p-5 text-white">
            <span className="flex items-center gap-3">
              <PhoneCall className="h-6 w-6" aria-hidden="true" />
              <span className="text-sm font-semibold">{t('emergency.call')}</span>
            </span>
            <span className="font-display text-3xl font-bold tabular">999</span>
          </a>

          <SectionCard title={t('warn.guidanceTitle')}>
            {guidance.loading ? (
              <LoadingState />
            ) : guidance.data ? (
              <div className="space-y-2 text-sm text-ink-soft">
                <p className="flex items-center gap-2 font-semibold text-danger">
                  <ShieldAlert className="h-4 w-4" aria-hidden="true" />
                  {localized(guidance.data.title_en, guidance.data.title_bn)}
                </p>
                <p>{localized(guidance.data.body_en, guidance.data.body_bn)}</p>
              </div>
            ) : (
              <ErrorState title={t('common.errorTitle')} onRetry={guidance.reload} retryLabel={t('common.retry')} />
            )}
          </SectionCard>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[0.9fr_1.1fr]">
        <SectionCard title={t('warn.recordTitle')} description={t('warn.recordBody')}>
          <div className="space-y-3">
            <Field label={t('warn.what')}>
              {(props) => <TextInput {...props} value={title} onChange={(event) => setTitle(event.target.value)} placeholder={t('warn.whatPlaceholder')} />}
            </Field>
            <Field label={t('warn.details')} optional>
              {(props) => <Textarea {...props} rows={2} value={description} onChange={(event) => setDescription(event.target.value)} />}
            </Field>
            <Field label={t('warn.level')}>
              {(props) => (
                <Select {...props} value={level} onChange={(event) => setLevel(event.target.value as WarningLevel)}>
                  {LEVELS.map((value) => (
                    <option key={value} value={value}>
                      {t(`level.${value}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <button type="button" className="btn btn-primary" onClick={record} disabled={saving || !title.trim()}>
              {saving ? t('common.saving') : t('warn.record')}
            </button>
          </div>
        </SectionCard>

        <SectionCard title={t('warn.myEvents')}>
          {events.loading ? (
            <LoadingState />
          ) : !events.data?.items.length ? (
            <EmptyState icon={<TriangleAlert className="h-8 w-8" />} title={t('warn.noEvents')} />
          ) : (
            <ul className="divide-y divide-line">
              {events.data.items.map((event) => (
                <li key={event.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">{event.title}</p>
                    <p className="text-caption text-ink-soft">{event.created_at.slice(0, 10)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={event.level} />
                    <StatusBadge status={event.status} />
                    {event.status === 'open' ? (
                      <button type="button" className="btn btn-secondary min-h-8 px-2 text-caption" onClick={() => changeStatus(event, 'acknowledge')}>
                        {t('warn.acknowledge')}
                      </button>
                    ) : null}
                    {event.status !== 'resolved' ? (
                      <button type="button" className="btn btn-ghost min-h-8 px-2 text-caption" onClick={() => changeStatus(event, 'resolve')}>
                        {t('warn.resolve')}
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>
    </div>
  )
}
