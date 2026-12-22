import { useEffect, useState, type FormEvent } from 'react'
import { FilePlus2, FolderHeart } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { EmptyState, ErrorState, LoadingState } from '../components/ui/feedback'
import { Field, Select, Textarea, TextInput } from '../components/ui/form'
import { PageHeader, Pagination } from '../components/ui/layout'
import { Modal } from '../components/ui/overlay'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { Consent, DischargeRecord, Page, RecordSummaryItem } from '../types/api'

const STATUSES = ['', 'draft', 'extracted', 'reviewed', 'verified', 'archived']
const PAGE_SIZE = 10

export default function Records() {
  const t = useT()
  const toast = useToast()
  const { user } = useAuth()
  const navigate = useNavigate()
  usePageTitle(`${t('nav.records')} - DischargeBridge BD`)

  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [title, setTitle] = useState('')
  const [hospitalName, setHospitalName] = useState('')
  const [admittedOn, setAdmittedOn] = useState('')
  const [dischargedOn, setDischargedOn] = useState('')
  const [sourceText, setSourceText] = useState('')
  const [patientId, setPatientId] = useState('')
  const [consents, setConsents] = useState<Consent[]>([])

  const isPatient = user?.role === 'patient'
  const isCaregiver = user?.role === 'caregiver'
  const canCreate = isPatient || isCaregiver

  // Caregivers must choose which consented patient the record belongs to.
  useEffect(() => {
    if (!open || !isCaregiver) return
    let cancelled = false
    api
      .get<Consent[]>('/api/v1/consents?direction=incoming')
      .then((rows) => {
        if (cancelled) return
        const active = rows.filter((row) => row.status === 'active')
        setConsents(active)
        setPatientId((current) => current || active[0]?.patient.id || '')
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [open, isCaregiver])

  const records = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (status) params.set('status', status)
    return api.get<Page<RecordSummaryItem>>(`/api/v1/discharges?${params.toString()}`)
  }, [status, page])

  const resetForm = () => {
    setTitle('')
    setHospitalName('')
    setAdmittedOn('')
    setDischargedOn('')
    setSourceText('')
    setError(null)
  }

  const onCreate = async (event: FormEvent) => {
    event.preventDefault()
    if (isCaregiver && !patientId) {
      setError(t('records.pickPatient'))
      return
    }
    setBusy(true)
    setError(null)
    try {
      const created = await api.post<DischargeRecord>('/api/v1/discharges', {
        title: title.trim() || undefined,
        hospital_name: hospitalName.trim() || undefined,
        admitted_on: admittedOn || undefined,
        discharged_on: dischargedOn || undefined,
        source_text: sourceText.trim() || undefined,
        patient_id: isCaregiver ? patientId : undefined,
      })
      toast.success(t('records.created'))
      setOpen(false)
      resetForm()
      navigate(`/app/records/${created.id}`)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <PageHeader
        title={t('nav.records')}
        subtitle={t('records.subtitle')}
        actions={
          canCreate ? (
            <button type="button" className="btn btn-primary" onClick={() => setOpen(true)}>
              <FilePlus2 className="h-4 w-4" aria-hidden="true" /> {t('records.add')}
            </button>
          ) : undefined
        }
      />

      <div className="mb-5 flex flex-wrap gap-2" role="group" aria-label={t('records.filter')}>
        {STATUSES.map((value) => (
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

      {records.loading ? (
        <LoadingState />
      ) : records.error ? (
        <ErrorState title={t('common.errorTitle')} message={errorText(records.error)} onRetry={records.reload} retryLabel={t('common.retry')} />
      ) : !records.data?.items.length ? (
        <EmptyState
          icon={<FolderHeart className="h-8 w-8" />}
          title={t('records.empty')}
          body={t('records.emptyBody')}
          action={
            canCreate ? (
              <button type="button" className="btn btn-primary" onClick={() => setOpen(true)}>
                {t('records.add')}
              </button>
            ) : undefined
          }
        />
      ) : (
        <>
          <ul className="grid gap-3">
            {records.data.items.map((record) => (
              <li key={record.id}>
                <Link to={`/app/records/${record.id}`} className="card flex flex-wrap items-center justify-between gap-3 p-4 transition-shadow hover:shadow-pop">
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink">{record.title || t('records.untitled')}</p>
                    <p className="mt-0.5 text-caption text-ink-soft">
                      {record.hospital_name || t('records.noHospital')}
                      {record.discharged_on ? ` · ${t('records.dischargedOn', { date: record.discharged_on })}` : ''}
                    </p>
                  </div>
                  <StatusBadge status={record.status} />
                </Link>
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} total={records.data.total} onPage={setPage} />
        </>
      )}

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={t('records.add')}
        description={t('records.addBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setOpen(false)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="submit" form="new-record" className="btn btn-primary" disabled={busy || (isCaregiver && !patientId)}>
              {busy ? t('common.saving') : t('common.save')}
            </button>
          </>
        }
      >
        <form id="new-record" onSubmit={onCreate} className="space-y-4" noValidate>
          {error ? <p className="rounded-control bg-danger-soft px-3 py-2 text-sm text-danger" role="alert">{error}</p> : null}
          {isCaregiver ? (
            consents.length ? (
              <Field label={t('records.patient')}>
                {(props) => (
                  <Select {...props} value={patientId} onChange={(event) => setPatientId(event.target.value)} required>
                    {consents.map((consent) => (
                      <option key={consent.id} value={consent.patient.id}>
                        {consent.patient.full_name}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            ) : (
              <p className="rounded-control bg-warning-soft px-3 py-2 text-sm text-warning">{t('records.noConsent')}</p>
            )
          ) : null}
          <Field label={t('records.title')} optional>
            {(props) => (
              <TextInput {...props} value={title} onChange={(event) => setTitle(event.target.value)} placeholder={t('records.titlePlaceholder')} />
            )}
          </Field>
          <Field label={t('records.hospital')} optional>
            {(props) => (
              <TextInput {...props} value={hospitalName} onChange={(event) => setHospitalName(event.target.value)} />
            )}
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('records.admittedOn')} optional>
              {(props) => (
                <TextInput {...props} type="date" value={admittedOn} max={dischargedOn || undefined} onChange={(event) => setAdmittedOn(event.target.value)} />
              )}
            </Field>
            <Field label={t('records.dischargedOnLabel')} optional>
              {(props) => (
                <TextInput {...props} type="date" value={dischargedOn} min={admittedOn || undefined} onChange={(event) => setDischargedOn(event.target.value)} />
              )}
            </Field>
          </div>
          <Field label={t('records.sourceText')} hint={t('records.sourceTextHint')} optional>
            {(props) => (
              <Textarea {...props} rows={6} value={sourceText} onChange={(event) => setSourceText(event.target.value)} />
            )}
          </Field>
          {user && user.role !== 'patient' ? (
            <p className="text-caption text-ink-soft">{t('records.assignedToYou')}</p>
          ) : null}
        </form>
      </Modal>
    </div>
  )
}
