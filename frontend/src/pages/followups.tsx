import { useState, type FormEvent } from 'react'
import { CalendarClock, CalendarPlus, Check, Clock, MapPin, X } from 'lucide-react'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, Select, TextInput } from '../components/ui/form'
import { PageHeader, Pagination } from '../components/ui/layout'
import { Modal } from '../components/ui/overlay'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { FollowUp, Page, RecordSummaryItem } from '../types/api'

const PAGE_SIZE = 10

const emptyForm = {
  discharge_record_id: '',
  scheduled_date: '',
  scheduled_time: '',
  hospital_name: '',
  doctor_name: '',
  purpose: '',
  investigations: '',
  notes: '',
}

export default function FollowUps() {
  const t = useT()
  const toast = useToast()
  usePageTitle(`${t('nav.followups')} - DischargeBridge BD`)

  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [form, setForm] = useState(emptyForm)
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [rescheduling, setRescheduling] = useState<FollowUp | null>(null)
  const [newDate, setNewDate] = useState('')
  const [newTime, setNewTime] = useState('')
  const [reason, setReason] = useState('')

  const appointments = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (status) params.set('status', status)
    return api.get<Page<FollowUp>>(`/api/v1/followups?${params.toString()}`)
  }, [page, status])

  const records = useAsync(() => api.get<Page<RecordSummaryItem>>('/api/v1/discharges?page_size=100'), [createOpen])

  const create = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setFormError(null)
    try {
      const investigations = form.investigations
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .map((name) => ({ name }))
      await api.post('/api/v1/followups', {
        discharge_record_id: form.discharge_record_id || undefined,
        scheduled_date: form.scheduled_date,
        scheduled_time: form.scheduled_time || undefined,
        hospital_name: form.hospital_name.trim() || undefined,
        doctor_name: form.doctor_name.trim() || undefined,
        purpose: form.purpose.trim() || undefined,
        investigations,
        notes: form.notes.trim() || undefined,
      })
      toast.success(t('followups.created'))
      setCreateOpen(false)
      setForm(emptyForm)
      appointments.reload()
    } catch (err) {
      setFormError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const setStatusOf = async (appointment: FollowUp, value: 'completed' | 'missed' | 'cancelled') => {
    try {
      await api.post(`/api/v1/followups/${appointment.id}/status`, { status: value })
      toast.success(t('followups.updated'))
      appointments.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const reschedule = async () => {
    if (!rescheduling) return
    setBusy(true)
    try {
      await api.post(`/api/v1/followups/${rescheduling.id}/reschedule`, {
        scheduled_date: newDate,
        scheduled_time: newTime || undefined,
        reason: reason.trim() || undefined,
      })
      toast.success(t('followups.rescheduled'))
      setRescheduling(null)
      setNewDate('')
      setNewTime('')
      setReason('')
      appointments.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('nav.followups')}
        subtitle={t('followups.subtitle')}
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            <CalendarPlus className="h-4 w-4" aria-hidden="true" /> {t('followups.add')}
          </button>
        }
      />

      <div className="flex flex-wrap gap-2" role="group" aria-label={t('records.filter')}>
        {['', 'scheduled', 'completed', 'missed', 'rescheduled', 'cancelled'].map((value) => (
          <button
            key={value || 'all'}
            type="button"
            aria-pressed={status === value}
            onClick={() => {
              setStatus(value)
              setPage(1)
            }}
            className={status === value ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
          >
            {value ? t(`status.${value}`) : t('common.all')}
          </button>
        ))}
      </div>

      {appointments.loading ? (
        <LoadingState />
      ) : appointments.error ? (
        <ErrorState title={t('common.errorTitle')} message={errorText(appointments.error)} onRetry={appointments.reload} retryLabel={t('common.retry')} />
      ) : !appointments.data?.items.length ? (
        <EmptyState icon={<CalendarClock className="h-8 w-8" />} title={t('followups.empty')} body={t('followups.emptyBody')} />
      ) : (
        <>
          <ul className="grid gap-3 sm:grid-cols-2">
            {appointments.data.items.map((item) => (
              <li key={item.id} className="card flex flex-col gap-2 p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium text-ink">{item.purpose || t('dash.followup')}</p>
                    <p className="mt-0.5 flex items-center gap-1.5 text-sm text-ink-soft">
                      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                      {item.scheduled_date}
                      {item.scheduled_time ? ` · ${item.scheduled_time.slice(0, 5)}` : ''}
                    </p>
                    {item.hospital_name ? (
                      <p className="mt-0.5 flex items-center gap-1.5 text-caption text-ink-soft">
                        <MapPin className="h-3.5 w-3.5" aria-hidden="true" /> {item.hospital_name}
                        {item.doctor_name ? ` · ${item.doctor_name}` : ''}
                      </p>
                    ) : null}
                  </div>
                  <StatusBadge status={item.status} />
                </div>

                {item.investigations.length ? (
                  <p className="text-caption text-ink-soft">
                    {t('recordDoc.investigations')}: {item.investigations.map((investigation) => investigation.name).join(', ')}
                  </p>
                ) : null}
                {item.rescheduled_from_id ? <p className="text-caption text-warning">{t('followups.rescheduledFrom')}</p> : null}

                {['scheduled', 'rescheduled'].includes(item.status) ? (
                  <div className="mt-auto flex flex-wrap gap-2 pt-2">
                    <button type="button" className="btn btn-primary min-h-9 px-3" onClick={() => setStatusOf(item, 'completed')}>
                      <Check className="h-4 w-4" aria-hidden="true" /> {t('followups.attended')}
                    </button>
                    <button type="button" className="btn btn-secondary min-h-9 px-3" onClick={() => setStatusOf(item, 'missed')}>
                      {t('status.missed')}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary min-h-9 px-3"
                      onClick={() => {
                        setRescheduling(item)
                        setNewDate('')
                        setNewTime(item.scheduled_time?.slice(0, 5) ?? '')
                        setReason('')
                      }}
                    >
                      {t('followups.reschedule')}
                    </button>
                    <button type="button" className="btn btn-danger-quiet min-h-9 px-3" onClick={() => setStatusOf(item, 'cancelled')}>
                      <X className="h-4 w-4" aria-hidden="true" /> {t('common.cancel')}
                    </button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} total={appointments.data.total} onPage={setPage} />
        </>
      )}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title={t('followups.add')}
        description={t('followups.addBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setCreateOpen(false)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="submit" form="new-followup" className="btn btn-primary" disabled={busy}>
              {busy ? t('common.saving') : t('common.save')}
            </button>
          </>
        }
      >
        <form id="new-followup" onSubmit={create} className="space-y-4" noValidate>
          {formError ? <InlineNotice tone="danger">{formError}</InlineNotice> : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('followups.date')}>
              {(props) => (
                <TextInput {...props} type="date" required value={form.scheduled_date} onChange={(event) => setForm({ ...form, scheduled_date: event.target.value })} />
              )}
            </Field>
            <Field label={t('followups.time')} optional>
              {(props) => (
                <TextInput {...props} type="time" value={form.scheduled_time} onChange={(event) => setForm({ ...form, scheduled_time: event.target.value })} />
              )}
            </Field>
            <Field label={t('records.hospital')} optional>
              {(props) => (
                <TextInput {...props} value={form.hospital_name} onChange={(event) => setForm({ ...form, hospital_name: event.target.value })} />
              )}
            </Field>
            <Field label={t('followups.doctor')} optional>
              {(props) => (
                <TextInput {...props} value={form.doctor_name} onChange={(event) => setForm({ ...form, doctor_name: event.target.value })} />
              )}
            </Field>
          </div>
          <Field label={t('followups.purpose')} optional>
            {(props) => (
              <TextInput {...props} value={form.purpose} onChange={(event) => setForm({ ...form, purpose: event.target.value })} />
            )}
          </Field>
          <Field label={t('recordDoc.investigations')} hint={t('followups.investigationsHint')} optional>
            {(props) => (
              <textarea
                {...props}
                rows={2}
                className="input"
                value={form.investigations}
                onChange={(event) => setForm({ ...form, investigations: event.target.value })}
                placeholder="CBC\nS. Creatinine"
              />
            )}
          </Field>
          <Field label={t('followups.record')} optional>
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
        open={rescheduling !== null}
        onClose={() => setRescheduling(null)}
        title={t('followups.reschedule')}
        description={t('followups.rescheduleBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setRescheduling(null)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="button" className="btn btn-primary" onClick={reschedule} disabled={busy || !newDate}>
              {t('common.save')}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('followups.date')}>
              {(props) => <TextInput {...props} type="date" required value={newDate} onChange={(event) => setNewDate(event.target.value)} />}
            </Field>
            <Field label={t('followups.time')} optional>
              {(props) => <TextInput {...props} type="time" value={newTime} onChange={(event) => setNewTime(event.target.value)} />}
            </Field>
          </div>
          <Field label={t('followups.reason')} optional>
            {(props) => <TextInput {...props} value={reason} onChange={(event) => setReason(event.target.value)} />}
          </Field>
        </div>
      </Modal>
    </div>
  )
}

