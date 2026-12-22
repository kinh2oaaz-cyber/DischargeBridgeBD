import { useEffect, useState, type FormEvent } from 'react'
import {
  CheckCircle2,
  ClipboardCheck,
  ClipboardPlus,
  History,
  RotateCcw,
  UserPlus,
  XCircle,
} from 'lucide-react'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, Select, Textarea, TextInput } from '../components/ui/form'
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
import type { CareTask, CareTaskEvent, Consent, Page, RecordSummaryItem } from '../types/api'

const TASK_TYPES = ['wound_care', 'investigation', 'diet', 'activity', 'medication_education', 'other'] as const
const PAGE_SIZE = 12

export default function Tasks() {
  const t = useT()
  const toast = useToast()
  const { user } = useAuth()
  usePageTitle(`${t('nav.tasks')} - DischargeBridge BD`)

  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [mine, setMine] = useState(false)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [form, setForm] = useState({
    title: '',
    description: '',
    task_type: 'other',
    due_date: '',
    discharge_record_id: '',
  })

  const [assigning, setAssigning] = useState<CareTask | null>(null)
  const [caregivers, setCaregivers] = useState<{ id: string; name: string }[]>([])
  const [assignTo, setAssignTo] = useState('')
  const [priority, setPriority] = useState<'low' | 'normal' | 'high'>('normal')
  const [assignNote, setAssignNote] = useState('')

  const [completing, setCompleting] = useState<CareTask | null>(null)
  const [completionNote, setCompletionNote] = useState('')

  const [eventsTask, setEventsTask] = useState<CareTask | null>(null)
  const [events, setEvents] = useState<CareTaskEvent[]>([])

  const tasks = useAsync(() => {
    if (mine) return api.get<Page<CareTask>>(`/api/v1/tasks/assigned?page=${page}&page_size=${PAGE_SIZE}`)
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (status) params.set('status', status)
    return api.get<Page<CareTask>>(`/api/v1/tasks?${params.toString()}`)
  }, [page, status, mine])

  const records = useAsync(() => api.get<Page<RecordSummaryItem>>('/api/v1/discharges?page_size=100'), [open])

  // Caregivers the patient can assign tasks to (active outgoing consents).
  useEffect(() => {
    if (!assigning) return
    api
      .get<Consent[]>('/api/v1/consents?direction=outgoing')
      .then((rows) => {
        const active = rows.filter((row) => row.status === 'active')
        const unique = new Map(active.map((row) => [row.caregiver.id, row.caregiver.full_name]))
        setCaregivers([...unique].map(([id, name]) => ({ id, name })))
      })
      .catch(() => undefined)
  }, [assigning])

  const create = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.post('/api/v1/tasks', {
        title: form.title.trim(),
        description: form.description.trim() || undefined,
        task_type: form.task_type,
        due_date: form.due_date || undefined,
        discharge_record_id: form.discharge_record_id || undefined,
      })
      toast.success(t('tasks.created'))
      setOpen(false)
      setForm({ title: '', description: '', task_type: 'other', due_date: '', discharge_record_id: '' })
      tasks.reload()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const assign = async () => {
    if (!assigning || !assignTo) return
    setBusy(true)
    try {
      await api.post(`/api/v1/tasks/${assigning.id}/assign`, {
        caregiver_user_id: assignTo,
        priority,
        note: assignNote.trim() || undefined,
      })
      toast.success(t('tasks.assigned'))
      setAssigning(null)
      setAssignTo('')
      setAssignNote('')
      tasks.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const accept = async (task: CareTask) => {
    try {
      await api.post(`/api/v1/tasks/${task.id}/accept`)
      toast.success(t('tasks.accepted'))
      tasks.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const complete = async () => {
    if (!completing) return
    setBusy(true)
    try {
      await api.post(`/api/v1/tasks/${completing.id}/complete`, { note: completionNote.trim() || undefined })
      toast.success(t('tasks.completed'))
      setCompleting(null)
      setCompletionNote('')
      tasks.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const setStatusOf = async (task: CareTask, value: 'done' | 'pending' | 'cancelled') => {
    try {
      await api.post(`/api/v1/tasks/${task.id}/status`, { status: value })
      tasks.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const openEvents = async (task: CareTask) => {
    setEventsTask(task)
    setEvents([])
    try {
      setEvents(await api.get<CareTaskEvent[]>(`/api/v1/tasks/${task.id}/events`))
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const canAssign = user?.role === 'patient' || user?.role === 'caregiver'

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('nav.tasks')}
        subtitle={t('tasks.subtitle')}
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setOpen(true)}>
            <ClipboardPlus className="h-4 w-4" aria-hidden="true" /> {t('tasks.add')}
          </button>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-2" role="group" aria-label={t('records.filter')}>
          {['', 'pending', 'assigned', 'in_progress', 'done', 'missed', 'cancelled'].map((value) => (
            <button
              key={value || 'all'}
              type="button"
              aria-pressed={!mine && status === value}
              disabled={mine}
              onClick={() => {
                setStatus(value)
                setPage(1)
              }}
              className={!mine && status === value ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
            >
              {value ? t(`status.${value}`) : t('common.all')}
            </button>
          ))}
        </div>
        <button
          type="button"
          aria-pressed={mine}
          onClick={() => {
            setMine((value) => !value)
            setPage(1)
          }}
          className={mine ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
        >
          {t('tasks.assignedToMe')}
        </button>
      </div>

      <SectionCard>
        {tasks.loading ? (
          <LoadingState />
        ) : tasks.error ? (
          <ErrorState title={t('common.errorTitle')} message={errorText(tasks.error)} onRetry={tasks.reload} retryLabel={t('common.retry')} />
        ) : !tasks.data?.items.length ? (
          <EmptyState icon={<ClipboardCheck className="h-8 w-8" />} title={t('tasks.empty')} body={t('tasks.emptyBody')} />
        ) : (
          <>
            <ul className="divide-y divide-line">
              {tasks.data.items.map((task) => (
                <li key={task.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className={`text-sm font-medium ${task.status === 'done' ? 'text-ink-soft line-through' : 'text-ink'}`}>
                      {task.title}
                    </p>
                    {task.description ? <p className="mt-0.5 text-caption text-ink-soft">{task.description}</p> : null}
                    <p className="mt-0.5 text-caption text-ink-faint">
                      {t(`taskType.${task.task_type}`)}
                      {task.due_date ? ` · ${task.due_date}` : ''}
                      {task.priority !== 'normal' ? ` · ${t(`tasks.priority.${task.priority}`)}` : ''}
                      {task.assigned_to_user_id ? ` · ${t('tasks.assigned')}` : ''}
                    </p>
                    {task.completion_note ? (
                      <p className="mt-0.5 text-caption text-success">{t('tasks.completionNote')}: {task.completion_note}</p>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={task.status} />
                    {task.due_date &&
                    !['done', 'cancelled'].includes(task.status) &&
                    task.due_date < new Date().toISOString().slice(0, 10) ? (
                      <span className="badge badge-danger">{t('tasks.overdue')}</span>
                    ) : null}
                    {task.assigned_to_user_id === user?.id && task.status === 'assigned' ? (
                      <button type="button" className="btn btn-primary min-h-9 px-3" onClick={() => accept(task)}>
                        {t('tasks.accept')}
                      </button>
                    ) : null}
                    {['assigned', 'in_progress', 'pending'].includes(task.status) &&
                    (task.assigned_to_user_id === user?.id || task.patient_user_id === user?.id) ? (
                      <button type="button" className="btn btn-secondary min-h-9 px-3" onClick={() => setCompleting(task)}>
                        {t('tasks.complete')}
                      </button>
                    ) : null}
                    {canAssign && task.status !== 'cancelled' ? (
                      <button type="button" className="btn btn-secondary min-h-9 px-2" onClick={() => setAssigning(task)} aria-label={t('tasks.assign')}>
                        <UserPlus className="h-4 w-4" aria-hidden="true" />
                      </button>
                    ) : null}
                    <button type="button" className="btn btn-ghost min-h-9 px-2" onClick={() => openEvents(task)} aria-label={t('tasks.history')}>
                      <History className="h-4 w-4" aria-hidden="true" />
                    </button>
                    {task.status === 'done' ? (
                      <button type="button" className="btn btn-ghost min-h-9 px-2" onClick={() => setStatusOf(task, 'pending')} aria-label={t('tasks.reopen')}>
                        <RotateCcw className="h-4 w-4" aria-hidden="true" />
                      </button>
                    ) : task.status === 'pending' && !task.assigned_to_user_id ? (
                      <button type="button" className="btn btn-primary min-h-9 px-3" onClick={() => setStatusOf(task, 'done')}>
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" /> {t('tasks.markDone')}
                      </button>
                    ) : null}
                    {task.status === 'pending' ? (
                      <button type="button" className="btn btn-danger-quiet min-h-9 px-2" onClick={() => setStatusOf(task, 'cancelled')} aria-label={t('common.cancel')}>
                        <XCircle className="h-4 w-4" aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
            <Pagination page={page} pageSize={PAGE_SIZE} total={tasks.data.total} onPage={setPage} />
          </>
        )}
      </SectionCard>

      {/* Create */}
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={t('tasks.add')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setOpen(false)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="submit" form="new-task" className="btn btn-primary" disabled={busy}>
              {busy ? t('common.saving') : t('common.save')}
            </button>
          </>
        }
      >
        <form id="new-task" onSubmit={create} className="space-y-4" noValidate>
          {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}
          <Field label={t('tasks.title')}>
            {(props) => <TextInput {...props} required value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} />}
          </Field>
          <Field label={t('tasks.description')} optional>
            {(props) => <Textarea {...props} rows={3} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />}
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('tasks.type')}>
              {(props) => (
                <Select {...props} value={form.task_type} onChange={(event) => setForm({ ...form, task_type: event.target.value })}>
                  {TASK_TYPES.map((type) => (
                    <option key={type} value={type}>{t(`taskType.${type}`)}</option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t('tasks.dueDate')} optional>
              {(props) => <TextInput {...props} type="date" value={form.due_date} onChange={(event) => setForm({ ...form, due_date: event.target.value })} />}
            </Field>
          </div>
          <Field label={t('meds.record')} optional>
            {(props) => (
              <Select {...props} value={form.discharge_record_id} onChange={(event) => setForm({ ...form, discharge_record_id: event.target.value })}>
                <option value="">{t('meds.noRecord')}</option>
                {(records.data?.items ?? []).map((record) => (
                  <option key={record.id} value={record.id}>{record.title || t('records.untitled')}</option>
                ))}
              </Select>
            )}
          </Field>
        </form>
      </Modal>

      {/* Assign */}
      <Modal
        open={assigning !== null}
        onClose={() => setAssigning(null)}
        title={t('tasks.assignTitle', { title: assigning?.title ?? '' })}
        description={t('tasks.assignBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setAssigning(null)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="button" className="btn btn-primary" onClick={assign} disabled={busy || !assignTo}>
              {t('tasks.assign')}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          {caregivers.length === 0 ? (
            <InlineNotice tone="warning">{t('tasks.noCaregivers')}</InlineNotice>
          ) : (
            <>
              <Field label={t('tasks.caregiver')}>
                {(props) => (
                  <Select {...props} value={assignTo} onChange={(event) => setAssignTo(event.target.value)}>
                    <option value="">{t('tasks.chooseCaregiver')}</option>
                    {caregivers.map((caregiver) => (
                      <option key={caregiver.id} value={caregiver.id}>{caregiver.name}</option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label={t('tasks.priorityLabel')}>
                {(props) => (
                  <Select {...props} value={priority} onChange={(event) => setPriority(event.target.value as typeof priority)}>
                    <option value="low">{t('tasks.priority.low')}</option>
                    <option value="normal">{t('tasks.priority.normal')}</option>
                    <option value="high">{t('tasks.priority.high')}</option>
                  </Select>
                )}
              </Field>
              <Field label={t('tasks.note')} optional>
                {(props) => <TextInput {...props} value={assignNote} onChange={(event) => setAssignNote(event.target.value)} />}
              </Field>
            </>
          )}
        </div>
      </Modal>

      {/* Complete */}
      <Modal
        open={completing !== null}
        onClose={() => setCompleting(null)}
        title={t('tasks.completeTitle', { title: completing?.title ?? '' })}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setCompleting(null)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="button" className="btn btn-primary" onClick={complete} disabled={busy}>
              {t('tasks.complete')}
            </button>
          </>
        }
      >
        <Field label={t('tasks.completionNoteLabel')} optional>
          {(props) => <Textarea {...props} rows={3} value={completionNote} onChange={(event) => setCompletionNote(event.target.value)} />}
        </Field>
      </Modal>

      {/* History */}
      <Modal open={eventsTask !== null} onClose={() => setEventsTask(null)} title={t('tasks.historyTitle')} size="md">
        {events.length === 0 ? (
          <p className="text-sm text-ink-soft">{t('tasks.noHistory')}</p>
        ) : (
          <ol className="space-y-2">
            {events.map((event) => (
              <li key={event.id} className="rounded-control border border-line px-3 py-2 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-ink">
                    {(() => {
                      const key = `tasks.event.${event.action}`
                      const label = t(key)
                      return label === key ? event.action : label
                    })()}
                  </span>
                  <span className="text-caption text-ink-soft">{event.created_at.slice(0, 16).replace('T', ' ')}</span>
                </div>
                {event.from_status || event.to_status ? (
                  <p className="text-caption text-ink-soft">
                    {event.from_status ?? '–'} → {event.to_status ?? '–'}
                  </p>
                ) : null}
                {event.detail && typeof event.detail.note === 'string' && event.detail.note ? (
                  <p className="text-caption text-ink-soft">{event.detail.note}</p>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </Modal>
    </div>
  )
}
