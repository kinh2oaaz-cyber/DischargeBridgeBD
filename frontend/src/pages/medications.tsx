import { useEffect, useState, type FormEvent } from 'react'
import { CalendarDays, Check, Pencil, Pill, Plus, SkipForward, Square, Trash2 } from 'lucide-react'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, Select, TextInput } from '../components/ui/form'
import { PageHeader, Pagination, SectionCard } from '../components/ui/layout'
import { Modal } from '../components/ui/overlay'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { Consent, MedicationHistoryItem, MedicationOrder, Page, RecordSummaryItem, ScheduleSlot } from '../types/api'

const today = () => new Date().toISOString().slice(0, 10)
const PAGE_SIZE = 10
const REASON_CODES = ['forgot', 'unavailable', 'unwell', 'unclear_instructions', 'intentional', 'other'] as const

const emptyForm = {
  name: '',
  generic_name: '',
  dosage_text: '',
  frequency_text: '',
  times_per_day: '',
  start_date: '',
  end_date: '',
  duration_text: '',
  special_instructions: '',
  schedule_times: '',
  discharge_record_id: '',
}

export default function Medications() {
  const t = useT()
  const toast = useToast()
  const { user } = useAuth()
  usePageTitle(`${t('nav.medications')} - DischargeBridge BD`)

  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [day, setDay] = useState(today())
  const [patientId, setPatientId] = useState<string>('')
  const [consents, setConsents] = useState<Consent[]>([])
  const [createOpen, setCreateOpen] = useState(false)
  const [form, setForm] = useState(emptyForm)
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [stopping, setStopping] = useState<MedicationOrder | null>(null)
  const [stopReason, setStopReason] = useState('')
  const [skipping, setSkipping] = useState<ScheduleSlot | null>(null)
  const [skipReason, setSkipReason] = useState('')
  const [skipNote, setSkipNote] = useState('')
  const [historyPage, setHistoryPage] = useState(1)
  const [correcting, setCorrecting] = useState<MedicationHistoryItem | null>(null)
  const [correctStatus, setCorrectStatus] = useState<'taken' | 'skipped' | 'missed'>('taken')
  const [correctReason, setCorrectReason] = useState('')
  const [correctNote, setCorrectNote] = useState('')

  const isPatient = user?.role === 'patient'
  const isCaregiver = user?.role === 'caregiver'
  const canUseDayView = isPatient || isCaregiver

  // Caregivers choose which consented patient the day view is for.
  useEffect(() => {
    if (!isCaregiver) return
    api
      .get<Consent[]>('/api/v1/consents?direction=incoming')
      .then((rows) => {
        const active = rows.filter((row) => row.status === 'active')
        setConsents(active)
        setPatientId((current) => current || active[0]?.patient.id || '')
      })
      .catch(() => undefined)
  }, [isCaregiver])

  const orders = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (status) params.set('status', status)
    return api.get<Page<MedicationOrder>>(`/api/v1/medications?${params.toString()}`)
  }, [page, status])

  const slots = useAsync(() => {
    const params = new URLSearchParams({ date: day })
    if (isCaregiver && patientId) params.set('patient_id', patientId)
    return api.get<ScheduleSlot[]>(`/api/v1/medications/schedule?${params.toString()}`)
  }, [day, patientId, isCaregiver, orders.data])

  const records = useAsync(() => api.get<Page<RecordSummaryItem>>('/api/v1/discharges?page_size=100'), [createOpen])
  const history = useAsync(
    () => api.get<Page<MedicationHistoryItem>>(`/api/v1/medications/history?page=${historyPage}&page_size=10`),
    [historyPage, orders.data],
  )

  const log = async (slot: ScheduleSlot, statusValue: 'taken' | 'skipped') => {
    try {
      await api.post(`/api/v1/medications/${slot.order_id}/logs`, {
        scheduled_for: `${day}T${slot.slot_time}:00+00:00`,
        status: statusValue,
      })
      toast.success(statusValue === 'taken' ? t('meds.loggedTaken') : t('meds.loggedSkipped'))
      slots.reload()
      history.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const create = async (event: FormEvent) => {
    event.preventDefault()
    if (!isPatient && !form.discharge_record_id) {
      setFormError(t('meds.recordRequired'))
      return
    }
    setBusy(true)
    setFormError(null)
    try {
      const times = form.schedule_times
        .split(',')
        .map((value) => value.trim())
        .filter(Boolean)
      await api.post('/api/v1/medications', {
        name: form.name.trim(),
        generic_name: form.generic_name.trim() || undefined,
        dosage_text: form.dosage_text.trim() || undefined,
        frequency_text: form.frequency_text.trim() || undefined,
        times_per_day: form.times_per_day ? Number(form.times_per_day) : undefined,
        start_date: form.start_date || undefined,
        end_date: form.end_date || undefined,
        duration_text: form.duration_text.trim() || undefined,
        special_instructions: form.special_instructions.trim() || undefined,
        schedule_times: times.length ? times : undefined,
        discharge_record_id: form.discharge_record_id || undefined,
      })
      toast.success(t('meds.created'))
      setCreateOpen(false)
      setForm(emptyForm)
      orders.reload()
      slots.reload()
    } catch (err) {
      setFormError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const stop = async () => {
    if (!stopping) return
    setBusy(true)
    try {
      await api.post(`/api/v1/medications/${stopping.id}/stop`, { reason: stopReason.trim() })
      toast.success(t('meds.stopped'))
      setStopping(null)
      setStopReason('')
      orders.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const submitSkip = async () => {
    if (!skipping) return
    setBusy(true)
    try {
      await api.post(`/api/v1/medications/${skipping.order_id}/logs`, {
        scheduled_for: `${day}T${skipping.slot_time}:00+00:00`,
        status: 'skipped',
        reason: skipReason || undefined,
        note: skipNote.trim() || undefined,
      })
      toast.success(t('meds.loggedSkipped'))
      setSkipping(null)
      setSkipReason('')
      setSkipNote('')
      slots.reload()
      history.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const submitCorrection = async () => {
    if (!correcting) return
    setBusy(true)
    try {
      await api.patch(`/api/v1/medications/logs/${correcting.id}`, {
        status: correctStatus,
        reason: correctStatus === 'taken' ? null : correctReason || null,
        note: correctNote.trim() || null,
      })
      toast.success(t('meds.corrected'))
      setCorrecting(null)
      history.reload()
      slots.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const remove = async (order: MedicationOrder) => {
    try {
      await api.delete(`/api/v1/medications/${order.id}`)
      toast.success(t('meds.deleted'))
      orders.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('nav.medications')}
        subtitle={t('meds.subtitle')}
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" /> {t('meds.add')}
          </button>
        }
      />

      {canUseDayView ? (
        <SectionCard
          title={t('meds.todayTitle')}
          description={t('meds.todayBody')}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              {isCaregiver && consents.length ? (
                <Select
                  aria-label={t('records.patient')}
                  value={patientId}
                  onChange={(event) => setPatientId(event.target.value)}
                  className="min-h-10 w-auto"
                >
                  {consents.map((consent) => (
                    <option key={consent.id} value={consent.patient.id}>
                      {consent.patient.full_name}
                    </option>
                  ))}
                </Select>
              ) : null}
              <TextInput
                type="date"
                aria-label={t('meds.pickDate')}
                value={day}
                onChange={(event) => setDay(event.target.value)}
                className="min-h-10 w-auto"
              />
            </div>
          }
        >
          {slots.loading ? (
            <LoadingState />
          ) : slots.error ? (
            <ErrorState title={t('common.errorTitle')} message={errorText(slots.error)} onRetry={slots.reload} retryLabel={t('common.retry')} />
          ) : !slots.data?.length ? (
            <EmptyState icon={<CalendarDays className="h-8 w-8" />} title={t('meds.noSlots')} body={t('meds.noSlotsBody')} />
          ) : (
            <ul className="divide-y divide-line">
              {slots.data.map((slot, index) => (
                <li key={`${slot.order_id}-${slot.slot_time}-${index}`} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink">{slot.name}</p>
                    <p className="text-caption text-ink-soft">
                      {slot.slot_time} · {slot.slot_label}
                      {slot.dosage_text ? ` · ${slot.dosage_text}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {slot.log ? (
                      <StatusBadge status={slot.log.status} />
                    ) : (
                      <>
                        <button type="button" className="btn btn-primary min-h-9 px-3" onClick={() => log(slot, 'taken')}>
                          <Check className="h-4 w-4" aria-hidden="true" /> {t('meds.taken')}
                        </button>
                        <button type="button" className="btn btn-secondary min-h-9 px-3" onClick={() => { setSkipping(slot); setSkipReason(''); setSkipNote('') }}>
                          <SkipForward className="h-4 w-4" aria-hidden="true" /> {t('meds.skipped')}
                        </button>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      ) : null}

      <SectionCard
        title={t('meds.listTitle')}
        description={t('meds.listBody')}
        actions={
          <Select aria-label={t('records.filter')} value={status} onChange={(event) => { setStatus(event.target.value); setPage(1) }} className="min-h-10 w-auto">
            <option value="">{t('common.all')}</option>
            <option value="active">{t('status.active')}</option>
            <option value="completed">{t('status.completed')}</option>
            <option value="stopped">{t('status.stopped')}</option>
            <option value="cancelled">{t('status.cancelled')}</option>
          </Select>
        }
      >
        {orders.loading ? (
          <LoadingState />
        ) : orders.error ? (
          <ErrorState title={t('common.errorTitle')} message={errorText(orders.error)} onRetry={orders.reload} retryLabel={t('common.retry')} />
        ) : !orders.data?.items.length ? (
          <EmptyState icon={<Pill className="h-8 w-8" />} title={t('meds.empty')} body={t('meds.emptyBody')} />
        ) : (
          <>
            <ul className="space-y-3">
              {orders.data.items.map((order) => (
                <li key={order.id} className="rounded-control border border-line p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-medium text-ink">
                        {order.name}
                        {order.generic_name ? <span className="text-ink-soft"> ({order.generic_name})</span> : null}
                      </p>
                      <p className="text-caption text-ink-soft">
                        {[order.dosage_text, order.frequency_text, order.duration_text].filter(Boolean).join(' · ') || t('meds.noDetails')}
                      </p>
                      {order.schedules.length ? (
                        <p className="mt-1 flex flex-wrap gap-1.5">
                          {order.schedules
                            .filter((schedule) => schedule.is_active)
                            .map((schedule) => (
                              <span key={schedule.id} className="badge badge-neutral">
                                {schedule.time_of_day.slice(0, 5)} {schedule.label ?? ''}
                              </span>
                            ))}
                        </p>
                      ) : null}
                      {order.start_date || order.end_date ? (
                        <p className="mt-1 text-caption text-ink-faint">
                          {order.start_date ?? '…'} → {order.end_date ?? '…'}
                        </p>
                      ) : null}
                      {order.stop_reason ? <p className="mt-1 text-caption text-danger">{t('meds.stopReason')}: {order.stop_reason}</p> : null}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={order.status} />
                      {order.status === 'active' ? (
                        <button
                          type="button"
                          className="btn btn-secondary min-h-9 px-3"
                          onClick={() => {
                            setStopping(order)
                            setStopReason('')
                          }}
                        >
                          <Square className="h-3.5 w-3.5" aria-hidden="true" /> {t('meds.stop')}
                        </button>
                      ) : null}
                      {isPatient ? (
                        <button
                          type="button"
                          className="btn btn-danger-quiet min-h-9 px-3"
                          onClick={() => remove(order)}
                          aria-label={t('common.delete')}
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </button>
                      ) : null}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
            <Pagination page={page} pageSize={PAGE_SIZE} total={orders.data.total} onPage={setPage} />
          </>
        )}
      </SectionCard>

      <SectionCard title={t('meds.historyTitle')} description={t('meds.historyBody')}>
        {history.loading ? (
          <LoadingState />
        ) : !history.data?.items.length ? (
          <EmptyState icon={<Pill className="h-8 w-8" />} title={t('meds.noHistory')} body={t('meds.noHistoryBody')} />
        ) : (
          <>
            <ul className="divide-y divide-line">
              {history.data.items.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">{item.medicine_name}</p>
                    <p className="text-caption text-ink-soft">
                      {item.scheduled_for.slice(0, 16).replace('T', ' ')}
                      {item.reason ? ` · ${t(`reason.${item.reason}`)}` : ''}
                      {item.note ? ` · ${item.note}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={item.status} />
                    {['taken', 'skipped', 'missed'].includes(item.status) ? (
                      <button
                        type="button"
                        className="btn btn-ghost min-h-9 px-2"
                        aria-label={t('meds.correct')}
                        onClick={() => {
                          setCorrecting(item)
                          setCorrectStatus(item.status as 'taken' | 'skipped' | 'missed')
                          setCorrectReason(item.reason ?? '')
                          setCorrectNote(item.note ?? '')
                        }}
                      >
                        <Pencil className="h-4 w-4" aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
            <Pagination page={historyPage} pageSize={10} total={history.data.total} onPage={setHistoryPage} />
          </>
        )}
      </SectionCard>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title={t('meds.add')}
        description={t('meds.addBody')}
        size="lg"
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setCreateOpen(false)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="submit" form="new-medication" className="btn btn-primary" disabled={busy}>
              {busy ? t('common.saving') : t('common.save')}
            </button>
          </>
        }
      >
        <form id="new-medication" onSubmit={create} className="space-y-4" noValidate>
          {formError ? <InlineNotice tone="danger">{formError}</InlineNotice> : null}
          <InlineNotice tone="info">{t('meds.prescriptionNotice')}</InlineNotice>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('meds.name')}>
              {(props) => (
                <TextInput {...props} required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="Amoxicillin" />
              )}
            </Field>
            <Field label={t('meds.generic')} optional>
              {(props) => (
                <TextInput {...props} value={form.generic_name} onChange={(event) => setForm({ ...form, generic_name: event.target.value })} />
              )}
            </Field>
            <Field label={t('meds.dosage')} optional>
              {(props) => (
                <TextInput {...props} value={form.dosage_text} onChange={(event) => setForm({ ...form, dosage_text: event.target.value })} placeholder="500 mg" />
              )}
            </Field>
            <Field label={t('meds.frequency')} optional>
              {(props) => (
                <TextInput {...props} value={form.frequency_text} onChange={(event) => setForm({ ...form, frequency_text: event.target.value })} placeholder="Three times daily" />
              )}
            </Field>
            <Field label={t('meds.timesPerDay')} optional>
              {(props) => (
                <TextInput {...props} type="number" min={1} max={12} value={form.times_per_day} onChange={(event) => setForm({ ...form, times_per_day: event.target.value })} />
              )}
            </Field>
            <Field label={t('meds.duration')} optional>
              {(props) => (
                <TextInput {...props} value={form.duration_text} onChange={(event) => setForm({ ...form, duration_text: event.target.value })} placeholder="5 days" />
              )}
            </Field>
            <Field label={t('meds.startDate')} optional>
              {(props) => (
                <TextInput {...props} type="date" value={form.start_date} max={form.end_date || undefined} onChange={(event) => setForm({ ...form, start_date: event.target.value })} />
              )}
            </Field>
            <Field label={t('meds.endDate')} optional>
              {(props) => (
                <TextInput {...props} type="date" value={form.end_date} min={form.start_date || undefined} onChange={(event) => setForm({ ...form, end_date: event.target.value })} />
              )}
            </Field>
          </div>
          <Field label={t('meds.scheduleTimes')} hint={t('meds.scheduleTimesHint')} optional>
            {(props) => (
              <TextInput {...props} value={form.schedule_times} onChange={(event) => setForm({ ...form, schedule_times: event.target.value })} placeholder="08:00, 14:00, 20:00" />
            )}
          </Field>
          <Field label={t('meds.instructions')} optional>
            {(props) => (
              <TextInput {...props} value={form.special_instructions} onChange={(event) => setForm({ ...form, special_instructions: event.target.value })} placeholder={t('meds.instructionsHint')} />
            )}
          </Field>
          <Field
            label={t('meds.record')}
            hint={isPatient ? t('meds.recordHintPatient') : t('meds.recordHintRequired')}
            optional={isPatient}
          >
            {(props) => (
              <Select {...props} value={form.discharge_record_id} onChange={(event) => setForm({ ...form, discharge_record_id: event.target.value })}>
                <option value="">{t('meds.noRecord')}</option>
                {(records.data?.items ?? []).map((record) => (
                  <option key={record.id} value={record.id}>
                    {record.title || t('records.untitled')} {record.discharged_on ? `· ${record.discharged_on}` : ''}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </form>
      </Modal>

      <Modal
        open={stopping !== null}
        onClose={() => setStopping(null)}
        title={t('meds.stopTitle', { name: stopping?.name ?? '' })}
        description={t('meds.stopBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setStopping(null)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="button" className="btn btn-danger" onClick={stop} disabled={busy || stopReason.trim().length < 3}>
              {t('meds.stop')}
            </button>
          </>
        }
      >
        <Field label={t('meds.stopReasonLabel')}>
          {(props) => (
            <TextInput
              {...props}
              value={stopReason}
              onChange={(event) => setStopReason(event.target.value)}
              placeholder={t('meds.stopReasonPlaceholder')}
            />
          )}
        </Field>
      </Modal>

      <Modal
        open={skipping !== null}
        onClose={() => setSkipping(null)}
        title={t('meds.skipTitle', { name: skipping?.name ?? '' })}
        description={t('meds.skipBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setSkipping(null)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="button" className="btn btn-primary" onClick={submitSkip} disabled={busy}>
              {t('common.save')}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label={t('meds.reason')} optional>
            {(props) => (
              <Select {...props} value={skipReason} onChange={(event) => setSkipReason(event.target.value)}>
                <option value="">{t('meds.noReason')}</option>
                {REASON_CODES.map((code) => (
                  <option key={code} value={code}>
                    {t(`reason.${code}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label={t('meds.note')} optional>
            {(props) => <TextInput {...props} value={skipNote} onChange={(event) => setSkipNote(event.target.value)} />}
          </Field>
          <p className="rounded-control bg-info-soft p-3 text-caption text-info">{t('meds.noExtraDose')}</p>
        </div>
      </Modal>

      <Modal
        open={correcting !== null}
        onClose={() => setCorrecting(null)}
        title={t('meds.correctTitle')}
        description={t('meds.correctBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setCorrecting(null)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="button" className="btn btn-primary" onClick={submitCorrection} disabled={busy}>
              {t('common.save')}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label={t('meds.status')}>
            {(props) => (
              <Select {...props} value={correctStatus} onChange={(event) => setCorrectStatus(event.target.value as typeof correctStatus)}>
                <option value="taken">{t('meds.taken')}</option>
                <option value="skipped">{t('meds.skipped')}</option>
                <option value="missed">{t('status.missed')}</option>
              </Select>
            )}
          </Field>
          {correctStatus !== 'taken' ? (
            <Field label={t('meds.reason')} optional>
              {(props) => (
                <Select {...props} value={correctReason} onChange={(event) => setCorrectReason(event.target.value)}>
                  <option value="">{t('meds.noReason')}</option>
                  {REASON_CODES.map((code) => (
                    <option key={code} value={code}>
                      {t(`reason.${code}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          ) : null}
          <Field label={t('meds.note')} optional>
            {(props) => <TextInput {...props} value={correctNote} onChange={(event) => setCorrectNote(event.target.value)} />}
          </Field>
          <p className="rounded-control bg-surface-sunken p-3 text-caption text-ink-soft">{t('meds.correctionNotice')}</p>
        </div>
      </Modal>
    </div>
  )
}
