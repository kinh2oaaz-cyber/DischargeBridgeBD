import { useState } from 'react'
import { Activity, Camera, ClipboardPlus, HeartPulse, Plus, Thermometer, Trash2 } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { WarningPanel } from '../components/WarningPanel'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, Select, Textarea, TextInput } from '../components/ui/form'
import { PageHeader, Pagination, SectionCard } from '../components/ui/layout'
import { useToast } from '../components/ui/toast'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useLocalized, useT } from '../i18n'
import { api, downloadFile } from '../services/api'
import { errorText } from '../services/errors'
import type {
  CheckInResponse,
  Page,
  SymptomCatalogueItem,
  SymptomCheckIn,
  WoundObservation,
} from '../types/api'

interface Catalogue {
  symptoms: SymptomCatalogueItem[]
  pain_scale: { key: string; min: number; max: number }[]
}

interface SymptomDraft {
  symptom_key: string
  custom_text: string
  severity: number
  trend: 'improving' | 'unchanged' | 'worsening'
}

const FEELINGS = [1, 2, 3, 4, 5]

interface InsightObservation {
  key: string
  severity: string
  params: Record<string, unknown>
}

interface Insights {
  days: number
  from: string
  to: string
  counts: Record<string, number>
  observations: InsightObservation[]
  disclaimer_key: string
}

export default function Recovery() {
  const t = useT()
  const localized = useLocalized()
  const toast = useToast()
  usePageTitle(`${t('nav.recovery')} - DischargeBridge BD`)

  const catalogue = useAsync(() => api.get<Catalogue>('/api/v1/recovery/catalogue'), [])
  const [page, setPage] = useState(1)
  const history = useAsync(
    () => api.get<Page<SymptomCheckIn>>(`/api/v1/recovery/checkins?page=${page}&page_size=10`),
    [page],
  )
  const wounds = useAsync(() => api.get<Page<WoundObservation>>('/api/v1/recovery/wounds?page_size=5'), [])
  const insights = useAsync(() => api.get<Insights>('/api/v1/recovery/insights?days=30'), [])

  // --- check-in form ---
  const [feeling, setFeeling] = useState(3)
  const [pain, setPain] = useState(0)
  const [painLocation, setPainLocation] = useState('')
  const [painTrend, setPainTrend] = useState<'' | 'improving' | 'unchanged' | 'worsening'>('')
  const [sleep, setSleep] = useState('')
  const [appetite, setAppetite] = useState('')
  const [mobility, setMobility] = useState('')
  const [notes, setNotes] = useState('')
  const [measurements, setMeasurements] = useState({
    temperature_c: '',
    systolic: '',
    diastolic: '',
    blood_glucose: '',
    oxygen_saturation: '',
  })
  const [symptoms, setSymptoms] = useState<SymptomDraft[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [warning, setWarning] = useState<CheckInResponse['warning'] | null>(null)

  // --- wound form ---
  const [woundOpen, setWoundOpen] = useState(false)
  const [woundFlags, setWoundFlags] = useState({
    redness: false,
    swelling: false,
    fluid_discharge: false,
    bleeding: false,
    appearance_change: false,
  })
  const [woundNotes, setWoundNotes] = useState('')
  const [woundPhoto, setWoundPhoto] = useState<File | null>(null)
  const [woundBusy, setWoundBusy] = useState(false)
  const [woundWarning, setWoundWarning] = useState<WoundObservation['warning'] | null>(null)

  const painLabel = pain === 0 ? 'none' : pain <= 3 ? 'mild' : pain <= 6 ? 'moderate' : 'severe'

  const submit = async () => {
    setBusy(true)
    setError(null)
    setWarning(null)
    try {
      const number = (value: string) => (value.trim() === '' ? undefined : Number(value))
      const result = await api.post<CheckInResponse>('/api/v1/recovery/checkins', {
        overall_feeling: feeling,
        pain_score: pain,
        pain_location: painLocation.trim() || undefined,
        pain_trend: painTrend || undefined,
        sleep_quality: number(sleep),
        appetite: number(appetite),
        mobility: number(mobility),
        temperature_c: number(measurements.temperature_c),
        systolic: number(measurements.systolic),
        diastolic: number(measurements.diastolic),
        blood_glucose: number(measurements.blood_glucose),
        oxygen_saturation: number(measurements.oxygen_saturation),
        notes: notes.trim() || undefined,
        symptoms: symptoms.map((symptom) => ({
          symptom_key: symptom.symptom_key || undefined,
          custom_text: symptom.custom_text || undefined,
          severity: symptom.severity,
          trend: symptom.trend,
        })),
      })
      toast.success(t('recovery.saved'))
      setWarning(result.warning)
      setNotes('')
      setSymptoms([])
      setPain(0)
      setPainLocation('')
      setPainTrend('')
      setMeasurements({ temperature_c: '', systolic: '', diastolic: '', blood_glucose: '', oxygen_saturation: '' })
      history.reload()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const submitWound = async () => {
    setWoundBusy(true)
    setWoundWarning(null)
    try {
      const form = new FormData()
      form.append('notes', woundNotes)
      for (const [key, value] of Object.entries(woundFlags)) form.append(key, String(value))
      if (woundPhoto) form.append('photo', woundPhoto)
      const result = await api.post<WoundObservation>('/api/v1/recovery/wounds', form)
      toast.success(t('recovery.woundSaved'))
      setWoundWarning(result.warning)
      setWoundFlags({ redness: false, swelling: false, fluid_discharge: false, bleeding: false, appearance_change: false })
      setWoundNotes('')
      setWoundPhoto(null)
      wounds.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setWoundBusy(false)
    }
  }

  const painPoints = (history.data?.items ?? [])
    .slice()
    .reverse()
    .filter((checkin) => checkin.pain_score !== null)
    .map((checkin) => ({ date: checkin.created_at.slice(5, 10), pain: checkin.pain_score }))

  return (
    <div className="space-y-6">
      <PageHeader title={t('nav.recovery')} subtitle={t('recovery.subtitle')} />

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <SectionCard title={t('recovery.checkinTitle')} description={t('recovery.checkinBody')}>
          <div className="space-y-5">
            {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

            <div>
              <p className="label">{t('recovery.feeling')}</p>
              <div className="flex flex-wrap gap-2" role="group" aria-label={t('recovery.feeling')}>
                {FEELINGS.map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={feeling === value}
                    onClick={() => setFeeling(value)}
                    className={`min-h-11 flex-1 rounded-control border px-2 text-xs font-medium transition-colors ${
                      feeling === value
                        ? 'border-primary bg-primary text-white'
                        : 'border-line bg-surface text-ink-soft hover:border-primary'
                    }`}
                  >
                    {t(`recovery.feeling.${value}`)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <label htmlFor="pain" className="label mb-0">
                  {t('recovery.pain')}
                </label>
                <span className="text-sm font-semibold text-ink tabular">
                  {pain}/10 · {t(`recovery.painLevel.${painLabel}`)}
                </span>
              </div>
              <input
                id="pain"
                type="range"
                min={0}
                max={10}
                step={1}
                value={pain}
                onChange={(event) => setPain(Number(event.target.value))}
                className="w-full accent-[var(--color-primary)]"
              />
              <p className="mt-1 text-caption text-ink-faint">{t('recovery.painNote')}</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <Field label={t('recovery.painLocation')} optional>
                  {(props) => (
                    <TextInput {...props} value={painLocation} onChange={(event) => setPainLocation(event.target.value)} placeholder={t('recovery.painLocationHint')} />
                  )}
                </Field>
                <Field label={t('recovery.painTrend')} optional>
                  {(props) => (
                    <Select {...props} value={painTrend} onChange={(event) => setPainTrend(event.target.value as typeof painTrend)}>
                      <option value="">{t('common.none')}</option>
                      <option value="improving">{t('recovery.trend.improving')}</option>
                      <option value="unchanged">{t('recovery.trend.unchanged')}</option>
                      <option value="worsening">{t('recovery.trend.worsening')}</option>
                    </Select>
                  )}
                </Field>
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-center justify-between">
                <p className="label mb-0">{t('recovery.symptoms')}</p>
                <button
                  type="button"
                  className="btn btn-secondary min-h-8 px-2 text-caption"
                  onClick={() =>
                    setSymptoms((rows) => [...rows, { symptom_key: '', custom_text: '', severity: 5, trend: 'unchanged' }])
                  }
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" /> {t('recovery.addSymptom')}
                </button>
              </div>
              {symptoms.length === 0 ? (
                <p className="text-caption text-ink-faint">{t('recovery.noSymptoms')}</p>
              ) : (
                <ul className="space-y-2">
                  {symptoms.map((symptom, index) => (
                    <li key={index} className="grid gap-2 rounded-control border border-line p-3 sm:grid-cols-[1.2fr_0.8fr_0.6fr_0.6fr_auto]">
                      <Select
                        aria-label={t('recovery.symptom')}
                        value={symptom.symptom_key}
                        onChange={(event) =>
                          setSymptoms((rows) => rows.map((row, i) => (i === index ? { ...row, symptom_key: event.target.value, custom_text: '' } : row)))
                        }
                      >
                        <option value="">{t('recovery.customSymptom')}</option>
                        {(catalogue.data?.symptoms ?? []).map((item) => (
                          <option key={item.key} value={item.key}>
                            {localized(item.en, item.bn)}
                          </option>
                        ))}
                      </Select>
                      <TextInput
                        aria-label={t('recovery.describeSymptom')}
                        placeholder={t('recovery.describeSymptom')}
                        value={symptom.custom_text}
                        disabled={Boolean(symptom.symptom_key)}
                        onChange={(event) =>
                          setSymptoms((rows) => rows.map((row, i) => (i === index ? { ...row, custom_text: event.target.value } : row)))
                        }
                      />
                      <Select
                        aria-label={t('recovery.severity')}
                        value={symptom.severity}
                        onChange={(event) =>
                          setSymptoms((rows) => rows.map((row, i) => (i === index ? { ...row, severity: Number(event.target.value) } : row)))
                        }
                      >
                        {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((value) => (
                          <option key={value} value={value}>
                            {value}
                          </option>
                        ))}
                      </Select>
                      <Select
                        aria-label={t('recovery.trend')}
                        value={symptom.trend}
                        onChange={(event) =>
                          setSymptoms((rows) =>
                            rows.map((row, i) => (i === index ? { ...row, trend: event.target.value as SymptomDraft['trend'] } : row)),
                          )
                        }
                      >
                        <option value="improving">{t('recovery.trend.improving')}</option>
                        <option value="unchanged">{t('recovery.trend.unchanged')}</option>
                        <option value="worsening">{t('recovery.trend.worsening')}</option>
                      </Select>
                      <button
                        type="button"
                        className="btn btn-danger-quiet min-h-10 px-2"
                        aria-label={t('common.delete')}
                        onClick={() => setSymptoms((rows) => rows.filter((_, i) => i !== index))}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <details className="rounded-control border border-line p-3">
              <summary className="cursor-pointer text-sm font-medium text-ink">
                {t('recovery.measurementsTitle')}
              </summary>
              <p className="mt-1 text-caption text-ink-soft">{t('recovery.measurementsBody')}</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <Field label={t('recovery.temperature')} optional>
                  {(props) => (
                    <TextInput {...props} type="number" step="0.1" min={30} max={45} value={measurements.temperature_c} onChange={(event) => setMeasurements({ ...measurements, temperature_c: event.target.value })} />
                  )}
                </Field>
                <div className="grid grid-cols-2 gap-2">
                  <Field label={t('recovery.systolic')} optional>
                    {(props) => (
                      <TextInput {...props} type="number" min={50} max={260} value={measurements.systolic} onChange={(event) => setMeasurements({ ...measurements, systolic: event.target.value })} />
                    )}
                  </Field>
                  <Field label={t('recovery.diastolic')} optional>
                    {(props) => (
                      <TextInput {...props} type="number" min={30} max={200} value={measurements.diastolic} onChange={(event) => setMeasurements({ ...measurements, diastolic: event.target.value })} />
                    )}
                  </Field>
                </div>
                <Field label={t('recovery.glucose')} optional>
                  {(props) => (
                    <TextInput {...props} type="number" step="0.1" min={10} max={800} value={measurements.blood_glucose} onChange={(event) => setMeasurements({ ...measurements, blood_glucose: event.target.value })} />
                  )}
                </Field>
                <Field label={t('recovery.spo2')} optional>
                  {(props) => (
                    <TextInput {...props} type="number" min={50} max={100} value={measurements.oxygen_saturation} onChange={(event) => setMeasurements({ ...measurements, oxygen_saturation: event.target.value })} />
                  )}
                </Field>
                <Field label={t('recovery.sleep')} optional>
                  {(props) => (
                    <Select {...props} value={sleep} onChange={(event) => setSleep(event.target.value)}>
                      <option value="">{t('common.none')}</option>
                      {[1, 2, 3, 4, 5].map((value) => (
                        <option key={value} value={value}>{t(`recovery.scale.${value}`)}</option>
                      ))}
                    </Select>
                  )}
                </Field>
                <Field label={t('recovery.appetite')} optional>
                  {(props) => (
                    <Select {...props} value={appetite} onChange={(event) => setAppetite(event.target.value)}>
                      <option value="">{t('common.none')}</option>
                      {[1, 2, 3, 4, 5].map((value) => (
                        <option key={value} value={value}>{t(`recovery.scale.${value}`)}</option>
                      ))}
                    </Select>
                  )}
                </Field>
                <Field label={t('recovery.mobility')} optional>
                  {(props) => (
                    <Select {...props} value={mobility} onChange={(event) => setMobility(event.target.value)}>
                      <option value="">{t('common.none')}</option>
                      {[1, 2, 3, 4, 5].map((value) => (
                        <option key={value} value={value}>{t(`recovery.scale.${value}`)}</option>
                      ))}
                    </Select>
                  )}
                </Field>
              </div>
            </details>

            <Field label={t('recovery.notes')} optional>
              {(props) => (
                <Textarea {...props} rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder={t('recovery.notesHint')} />
              )}
            </Field>

            {warning ? <WarningPanel warning={warning} /> : null}

            <button type="button" className="btn btn-primary" onClick={submit} disabled={busy}>
              <ClipboardPlus className="h-4 w-4" aria-hidden="true" />
              {busy ? t('common.saving') : t('recovery.saveCheckin')}
            </button>
          </div>
        </SectionCard>

        <div className="space-y-6">
          <SectionCard
            title={t('recovery.woundTitle')}
            description={t('recovery.woundBody')}
            actions={
              <button type="button" className="btn btn-ghost min-h-9" onClick={() => setWoundOpen((value) => !value)}>
                <Camera className="h-4 w-4" aria-hidden="true" /> {woundOpen ? t('common.close') : t('recovery.addWound')}
              </button>
            }
          >
            {woundOpen ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2">
                  {(
                    [
                      ['redness', 'recovery.redness'],
                      ['swelling', 'recovery.swelling'],
                      ['fluid_discharge', 'recovery.discharge'],
                      ['bleeding', 'recovery.bleeding'],
                      ['appearance_change', 'recovery.appearance'],
                    ] as const
                  ).map(([key, label]) => (
                    <label key={key} className="flex items-center gap-2 rounded-control border border-line px-3 py-2 text-sm">
                      <input
                        type="checkbox"
                        className="h-4 w-4 accent-[var(--color-primary)]"
                        checked={woundFlags[key]}
                        onChange={(event) => setWoundFlags({ ...woundFlags, [key]: event.target.checked })}
                      />
                      {t(label)}
                    </label>
                  ))}
                </div>
                <Field label={t('recovery.woundNotes')} optional>
                  {(props) => <Textarea {...props} rows={2} value={woundNotes} onChange={(event) => setWoundNotes(event.target.value)} />}
                </Field>
                <Field label={t('recovery.photo')} hint={t('recovery.photoHint')} optional>
                  {(props) => (
                    <input
                      {...props}
                      type="file"
                      accept="image/jpeg,image/png"
                      className="input file:mr-3 file:rounded file:border-0 file:bg-primary-soft file:px-2 file:py-1 file:text-primary-strong"
                      onChange={(event) => setWoundPhoto(event.target.files?.[0] ?? null)}
                    />
                  )}
                </Field>
                {woundWarning ? <WarningPanel warning={woundWarning} /> : null}
                <button type="button" className="btn btn-primary" onClick={submitWound} disabled={woundBusy}>
                  {woundBusy ? t('common.saving') : t('recovery.saveWound')}
                </button>
                <p className="text-caption text-ink-faint">{t('recovery.woundDisclaimer')}</p>
              </div>
            ) : null}

            {wounds.loading ? (
              <LoadingState />
            ) : wounds.data?.items.length ? (
              <ul className="mt-3 divide-y divide-line">
                {wounds.data.items.map((wound) => (
                  <li key={wound.id} className="py-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-medium text-ink">{wound.observed_at.slice(0, 10)}</p>
                      {wound.has_photo ? (
                        <button
                          type="button"
                          className="btn btn-ghost min-h-8 px-2 text-caption"
                          onClick={() => downloadFile(`/api/v1/recovery/wounds/${wound.id}/photo`, 'wound-photo')}
                        >
                          {t('recovery.viewPhoto')}
                        </button>
                      ) : null}
                    </div>
                    <p className="mt-1 flex flex-wrap gap-1 text-caption text-ink-soft">
                      {[wound.redness && t('recovery.redness'), wound.swelling && t('recovery.swelling'), wound.fluid_discharge && t('recovery.discharge'), wound.bleeding && t('recovery.bleeding'), wound.appearance_change && t('recovery.appearance')]
                        .filter(Boolean)
                        .join(' · ') || t('common.none')}
                    </p>
                    {wound.notes ? <p className="text-caption text-ink-soft">{wound.notes}</p> : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-caption text-ink-faint">{t('recovery.noWounds')}</p>
            )}
          </SectionCard>
        </div>
      </div>

      <SectionCard title={t('insights.title')} description={t('insights.range', { days: insights.data?.days ?? 30 })}>
        {insights.loading ? (
          <LoadingState />
        ) : insights.error || !insights.data ? (
          <ErrorState title={t('common.errorTitle')} message={errorText(insights.error)} onRetry={insights.reload} retryLabel={t('common.retry')} />
        ) : (
          <div className="space-y-3">
            <ul className="space-y-2">
              {insights.data.observations.map((observation, index) => (
                <li key={`${observation.key}-${index}`} className="flex items-start gap-2 text-sm text-ink">
                  <span
                    className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                      observation.severity === 'attention' ? 'bg-warning' : 'bg-primary'
                    }`}
                    aria-hidden="true"
                  />
                  <div>
                    <p>{t(`insights.obs.${observation.key}`, observation.params as Record<string, string | number>)}</p>
                    {observation.key === 'repeated_symptoms' ? (
                      <ul className="mt-1 list-disc pl-5 text-caption text-ink-soft">
                        {(observation.params.symptoms as { label: string; count: number }[] | undefined)?.map((item) => (
                          <li key={item.label}>
                            {item.label} · {item.count}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
            <p className="rounded-control bg-surface-sunken p-3 text-caption text-ink-soft">
              {t('insights.disclaimer')}
            </p>
          </div>
        )}
      </SectionCard>

      <SectionCard title={t('recovery.historyTitle')} description={t('recovery.historyBody')}>
        {history.loading ? (
          <LoadingState />
        ) : history.error ? (
          <ErrorState title={t('common.errorTitle')} message={errorText(history.error)} onRetry={history.reload} retryLabel={t('common.retry')} />
        ) : !history.data?.items.length ? (
          <EmptyState icon={<HeartPulse className="h-8 w-8" />} title={t('recovery.noHistory')} body={t('recovery.noHistoryBody')} />
        ) : (
          <>
            {painPoints.length ? (
              <div className="mb-4">
                <h3 className="text-sm font-semibold text-ink">{t('recovery.painChart')}</h3>
                <p className="text-caption text-ink-soft">{t('recovery.painChartBody')}</p>
                <div className="mt-2 h-48 w-full" role="img" aria-label={t('recovery.painChart')}>
                  <ResponsiveContainer>
                    <BarChart data={painPoints} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-line)" vertical={false} />
                      <XAxis dataKey="date" tick={{ fontSize: 12, fill: 'var(--color-ink-soft)' }} />
                      <YAxis domain={[0, 10]} ticks={[0, 2, 4, 6, 8, 10]} tick={{ fontSize: 12, fill: 'var(--color-ink-soft)' }} />
                      <Tooltip
                        formatter={(value) => [`${value}/10`, t('recovery.painShort')]}
                        contentStyle={{ borderRadius: 12, border: '1px solid var(--color-line)', fontSize: 12 }}
                      />
                      <Bar dataKey="pain" fill="var(--color-primary)" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ) : null}
            <ul className="divide-y divide-line">
              {history.data.items.map((checkin) => (
                <li key={checkin.id} className="py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-medium text-ink">
                      {checkin.created_at.slice(0, 16).replace('T', ' ')}
                    </p>
                    <div className="flex items-center gap-2">
                      <span className="badge badge-neutral">
                        <Activity className="h-3.5 w-3.5" aria-hidden="true" /> {t(`recovery.feeling.${checkin.overall_feeling}`)}
                      </span>
                      {checkin.pain_score !== null ? (
                        <span className={`badge ${checkin.pain_score >= 7 ? 'badge-danger' : checkin.pain_score >= 4 ? 'badge-warning' : 'badge-success'}`}>
                          {t('recovery.painShort')} {checkin.pain_score}/10
                        </span>
                      ) : null}
                    </div>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-caption text-ink-soft">
                    {checkin.temperature_c !== null ? (
                      <span className="inline-flex items-center gap-1">
                        <Thermometer className="h-3.5 w-3.5" aria-hidden="true" /> {checkin.temperature_c}°C
                      </span>
                    ) : null}
                    {checkin.systolic !== null ? <span>BP {checkin.systolic}/{checkin.diastolic}</span> : null}
                    {checkin.oxygen_saturation !== null ? <span>SpO₂ {checkin.oxygen_saturation}%</span> : null}
                    {checkin.blood_glucose !== null ? <span>{t('recovery.glucoseShort')} {checkin.blood_glucose}</span> : null}
                    {checkin.pain_location ? <span>{checkin.pain_location}</span> : null}
                  </div>
                  {checkin.notes ? <p className="mt-1 text-sm text-ink-soft">{checkin.notes}</p> : null}
                </li>
              ))}
            </ul>
            <Pagination page={page} pageSize={10} total={history.data.total} onPage={setPage} />
          </>
        )}
      </SectionCard>
    </div>
  )
}
