import { useState, type FormEvent } from 'react'
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  FileText,
  FileUp,
  History,
  Pencil,
  Plus,
  Printer,
  RefreshCw,
  ScanText,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, TextInput } from '../components/ui/form'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { ConfirmDialog, Modal } from '../components/ui/overlay'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api, downloadFile, openFile } from '../services/api'
import { errorText } from '../services/errors'
import type {
  CareTask,
  DischargeDocument,
  DischargeRecord,
  Extraction,
  ExtractedFollowUp,
  ExtractedInstruction,
  ExtractedMedication,
  FollowUp,
  MedicationOrder,
  WarningEvent,
} from '../types/api'

interface RecordDetail {
  record: DischargeRecord
  documents: DischargeDocument[]
  extraction: Extraction | null
  medication_orders: MedicationOrder[]
  follow_ups: FollowUp[]
  care_tasks: CareTask[]
  warning_events: WarningEvent[]
}

interface Summary {
  patient: { name: string; discharged_on: string | null; hospital_name: string | null }
  diagnosis: string | null
  medications: { name: string; dosage_text: string | null; frequency_text: string | null }[]
  follow_ups: { scheduled_date: string; purpose: string | null }[]
  warnings: { title: string; level: string }[]
  explanation_en: string | null
  explanation_bn: string | null
  disclaimer: string
  generated_at: string
}

const confidenceTone = (value?: number | null) =>
  value == null ? 'text-ink-faint' : value >= 0.8 ? 'text-success' : value >= 0.5 ? 'text-warning' : 'text-danger'

export default function RecordDetailPage() {
  const { id = '' } = useParams()
  const t = useT()
  const toast = useToast()
  const navigate = useNavigate()
  const { user } = useAuth()

  const detail = useAsync(() => api.get<RecordDetail>(`/api/v1/discharges/${id}`), [id])
  const versions = useAsync(
    () => api.get<Extraction[]>(`/api/v1/discharges/${id}/extractions`).catch(() => []),
    [id, detail.data?.extraction?.id],
  )
  usePageTitle(`${detail.data?.record.title || t('records.untitled')} - DischargeBridge BD`)

  const [busy, setBusy] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [interpretingDoc, setInterpretingDoc] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [editOpen, setEditOpen] = useState(false)
  const [correctOpen, setCorrectOpen] = useState(false)
  const [summary, setSummary] = useState<Summary | null>(null)
  const [summaryOpen, setSummaryOpen] = useState(false)
  const [pdfLang, setPdfLang] = useState<'en' | 'bn'>('en')

  const record = detail.data?.record
  const extraction = detail.data?.extraction ?? null
  const isOwner = user?.id === record?.patient_user_id
  const canInterpret = ['patient', 'caregiver', 'system_admin'].includes(user?.role ?? '')

  const uploadFile = async (file: File) => {
    setUploading(true)
    try {
      const form = new FormData()
      form.append('file', file)
      await api.post(`/api/v1/discharges/${id}/documents`, form)
      toast.success(t('recordDoc.uploaded'))
      detail.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setUploading(false)
    }
  }

  const interpret = async (documentId?: string) => {
    setInterpretingDoc(documentId ?? 'text')
    try {
      await api.post<Extraction>(`/api/v1/discharges/${id}/interpret`, documentId ? { document_id: documentId } : {})
      toast.success(t('recordDoc.interpreted'))
      detail.reload()
      versions.reload()
    } catch (err) {
      toast.error(errorText(err))
      detail.reload()
    } finally {
      setInterpretingDoc(null)
    }
  }

  const confirm = async () => {
    setConfirming(true)
    try {
      const result = await api.post<{ detail: string; created: Record<string, number> }>(
        `/api/v1/discharges/${id}/extraction/confirm`,
      )
      const created = Object.values(result.created).reduce((sum, value) => sum + value, 0)
      toast.success(created > 0 ? t('recordDoc.confirmed', { count: created }) : t('recordDoc.alreadyConfirmed'))
      detail.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setConfirming(false)
    }
  }

  const verify = async () => {
    setBusy('verify')
    try {
      await api.post(`/api/v1/discharges/${id}/verify`)
      toast.success(t('recordDoc.verified'))
      detail.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(null)
    }
  }

  const removeRecord = async () => {
    setDeleting(true)
    try {
      await api.delete(`/api/v1/discharges/${id}`)
      toast.success(t('recordDoc.deleted'))
      navigate('/app/records')
    } catch (err) {
      toast.error(errorText(err))
      setDeleting(false)
    }
  }

  const openSummary = async () => {
    try {
      const data = await api.get<Summary>(`/api/v1/discharges/${id}/summary`)
      setSummary(data)
      setSummaryOpen(true)
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  if (detail.loading) return <LoadingState />
  if (detail.error || !detail.data || !record) {
    return (
      <ErrorState
        title={t('common.errorTitle')}
        message={errorText(detail.error)}
        onRetry={detail.reload}
        retryLabel={t('common.retry')}
      />
    )
  }

  return (
    <div className="space-y-6">
      <Link to="/app/records" className="inline-flex items-center gap-2 text-sm font-medium text-primary">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> {t('nav.records')}
      </Link>

      <PageHeader
        eyebrow={record.hospital_name || undefined}
        title={record.title || t('records.untitled')}
        subtitle={[
          record.discharged_on ? t('records.dischargedOn', { date: record.discharged_on }) : null,
          record.admitted_on ? t('records.admittedOnLabel', { date: record.admitted_on }) : null,
        ]
          .filter(Boolean)
          .join(' · ')}
        actions={
          <>
            <StatusBadge status={record.status} />
            <button type="button" className="btn btn-secondary" onClick={openSummary}>
              <Printer className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.summary')}
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => setEditOpen(true)}>
              <Pencil className="h-4 w-4" aria-hidden="true" /> {t('common.edit')}
            </button>
            {isOwner || user?.role === 'system_admin' ? (
              <button type="button" className="btn btn-danger-quiet" onClick={() => setDeleteOpen(true)}>
                <Trash2 className="h-4 w-4" aria-hidden="true" /> {t('common.delete')}
              </button>
            ) : null}
          </>
        }
      />

      {/* Interpretation */}
      <SectionCard
        title={t('recordDoc.interpretation')}
        description={t('recordDoc.interpretationBody')}
        actions={
          canInterpret ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => interpret()}
              disabled={interpretingDoc !== null || !record.source_text}
              title={!record.source_text ? t('recordDoc.noPastedText') : undefined}
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              {interpretingDoc === 'text' ? t('recordDoc.reading') : t('recordDoc.readText')}
            </button>
          ) : undefined
        }
      >
        {!extraction ? (
          <EmptyState
            icon={<ScanText className="h-8 w-8" />}
            title={t('recordDoc.noExtraction')}
            body={canInterpret ? t('recordDoc.noExtractionBody') : t('recordDoc.noExtractionProfessional')}
          />
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge badge-neutral">
                <History className="h-3.5 w-3.5" aria-hidden="true" /> v{extraction.version}
              </span>
              <StatusBadge status={extraction.extraction_source} />
              <span className="badge badge-neutral">{extraction.model_used ?? t('common.unknown')}</span>
              {extraction.needs_review ? <span className="badge badge-warning">{t('recordDoc.humanReview')}</span> : null}
            </div>

            <InlineNotice tone="info">{t('recordDoc.aiNotice')}</InlineNotice>

            {extraction.missing_fields.length || extraction.ambiguous_fields.length ? (
              <div className="grid gap-3 sm:grid-cols-2">
                {extraction.missing_fields.length ? (
                  <div className="rounded-control bg-warning-soft p-3 text-warning">
                    <p className="text-sm font-semibold">{t('recordDoc.missing')}</p>
                    <ul className="mt-1 flex flex-wrap gap-1.5 text-caption">
                      {extraction.missing_fields.map((field) => (
                        <li key={field} className="rounded-full bg-white/60 px-2 py-0.5">{field}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {extraction.ambiguous_fields.length ? (
                  <div className="rounded-control bg-danger-soft p-3 text-danger">
                    <p className="text-sm font-semibold">{t('recordDoc.unclear')}</p>
                    <ul className="mt-1 flex flex-wrap gap-1.5 text-caption">
                      {extraction.ambiguous_fields.map((field) => (
                        <li key={field} className="rounded-full bg-white/60 px-2 py-0.5">{field}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : null}

            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              {[
                ['patient_name', t('recordDoc.patient'), extraction.patient_name],
                ['hospital_name', t('recordDoc.hospital'), extraction.hospital_name],
                ['discharge_date', t('recordDoc.dischargeDate'), extraction.discharge_date],
                ['diagnosis', t('recordDoc.diagnosis'), extraction.diagnosis],
              ].map(([key, label, value]) => (
                <div key={key as string} className="rounded-control border border-line p-3">
                  <dt className="text-caption text-ink-soft">{label}</dt>
                  <dd className="mt-0.5 font-medium text-ink">{value || t('common.notAvailable')}</dd>
                </div>
              ))}
            </dl>

            <ExtractionLists extraction={extraction} />

            <div className="rounded-control bg-surface-sunken p-4">
              <h3 className="text-sm font-semibold text-ink">{t('recordDoc.explanation')}</h3>
              {extraction.explanation_en ? (
                <p className="mt-1 whitespace-pre-line text-sm text-ink-soft">{extraction.explanation_en}</p>
              ) : null}
              {extraction.explanation_bn ? (
                <p className="mt-2 whitespace-pre-line text-sm text-ink-soft" lang="bn">{extraction.explanation_bn}</p>
              ) : (
                <p className="mt-2 text-caption text-ink-faint">{t('recordDoc.noBanglaExplanation')}</p>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn-primary" onClick={confirm} disabled={confirming}>
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                {confirming ? t('common.saving') : t('recordDoc.confirm')}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setCorrectOpen(true)}>
                <Pencil className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.correct')}
              </button>
              {user?.role === 'professional' ? (
                <button type="button" className="btn btn-secondary" onClick={verify} disabled={busy === 'verify'}>
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.verify')}
                </button>
              ) : null}
            </div>
          </div>
        )}
      </SectionCard>

      {user?.role === 'professional' ? (
        <DifferentialDiagnosisCard recordId={id} extraction={extraction} />
      ) : null}

      {/* Documents */}
      <SectionCard
        title={t('recordDoc.documents')}
        description={t('recordDoc.documentsBody')}
        actions={
          <label className={`btn btn-secondary cursor-pointer ${uploading ? 'pointer-events-none opacity-60' : ''}`}>
            <FileUp className="h-4 w-4" aria-hidden="true" />
            {uploading ? t('recordDoc.uploading') : t('recordDoc.upload')}
            <input
              type="file"
              className="sr-only"
              accept="application/pdf,image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif,.webp"
              disabled={uploading}
              onChange={(event) => {
                const file = event.target.files?.[0]
                if (file) uploadFile(file)
                event.target.value = ''
              }}
            />
          </label>
        }
      >
        {detail.data.documents.length === 0 ? (
          <EmptyState icon={<FileText className="h-8 w-8" />} title={t('recordDoc.noDocuments')} body={t('recordDoc.noDocumentsBody')} />
        ) : (
          <ul className="divide-y divide-line">
            {detail.data.documents.map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{doc.original_filename}</p>
                  <p className="text-caption text-ink-soft">
                    {(doc.size_bytes / 1024).toFixed(0)} KB · {doc.content_type.replace('application/', '').replace('image/', '')}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={doc.extraction_status} />
                  {canInterpret ? (
                    <button
                      type="button"
                      className="btn btn-ghost min-h-9 px-2"
                      onClick={() => interpret(doc.id)}
                      disabled={interpretingDoc !== null}
                    >
                      <RefreshCw className={`h-4 w-4 ${interpretingDoc === doc.id ? 'animate-spin' : ''}`} aria-hidden="true" />
                      {t('recordDoc.read')}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="btn btn-ghost min-h-9 px-2"
                    onClick={() => downloadFile(`/api/v1/discharges/${id}/documents/${doc.id}/download`, doc.original_filename)}
                  >
                    <Download className="h-4 w-4" aria-hidden="true" />
                    <span className="sr-only">{t('recordDoc.download')}</span>
                  </button>
                  {isOwner || user?.role === 'system_admin' ? (
                    <button
                      type="button"
                      className="btn btn-danger-quiet min-h-9 px-2"
                      onClick={async () => {
                        try {
                          await api.delete(`/api/v1/discharges/${id}/documents/${doc.id}`)
                          toast.success(t('recordDoc.documentDeleted'))
                          detail.reload()
                        } catch (err) {
                          toast.error(errorText(err))
                        }
                      }}
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                      <span className="sr-only">{t('common.delete')}</span>
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      {/* Care plan */}
      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard title={t('nav.medications')} actions={<Link to="/app/medications" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
          {detail.data.medication_orders.length === 0 ? (
            <p className="text-sm text-ink-soft">{t('recordDoc.noPlanItems')}</p>
          ) : (
            <ul className="divide-y divide-line">
              {detail.data.medication_orders.map((order) => (
                <li key={order.id} className="py-2.5">
                  <p className="text-sm font-medium text-ink">{order.name}</p>
                  <p className="text-caption text-ink-soft">
                    {[order.dosage_text, order.frequency_text, order.duration_text].filter(Boolean).join(' · ')}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title={t('nav.followups')} actions={<Link to="/app/followups" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
          {detail.data.follow_ups.length === 0 ? (
            <p className="text-sm text-ink-soft">{t('recordDoc.noPlanItems')}</p>
          ) : (
            <ul className="divide-y divide-line">
              {detail.data.follow_ups.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-2 py-2.5">
                  <div>
                    <p className="text-sm font-medium text-ink">{item.purpose || t('dash.followup')}</p>
                    <p className="text-caption text-ink-soft">
                      {item.scheduled_date}
                      {item.doctor_name ? ` · ${item.doctor_name}` : ''}
                    </p>
                  </div>
                  <StatusBadge status={item.status} />
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title={t('nav.tasks')} actions={<Link to="/app/tasks" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
          {detail.data.care_tasks.length === 0 ? (
            <p className="text-sm text-ink-soft">{t('recordDoc.noPlanItems')}</p>
          ) : (
            <ul className="divide-y divide-line">
              {detail.data.care_tasks.map((task) => (
                <li key={task.id} className="flex items-center justify-between gap-2 py-2.5">
                  <p className="text-sm text-ink">{task.title}</p>
                  <StatusBadge status={task.status} />
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title={t('nav.warnings')} actions={<Link to="/app/warnings" className="btn btn-ghost min-h-9">{t('common.viewAll')}</Link>}>
          {detail.data.warning_events.length === 0 ? (
            <p className="text-sm text-ink-soft">{t('recordDoc.noPlanItems')}</p>
          ) : (
            <ul className="divide-y divide-line">
              {detail.data.warning_events.map((event) => (
                <li key={event.id} className="flex items-center justify-between gap-2 py-2.5">
                  <p className="text-sm text-ink">{event.title}</p>
                  <StatusBadge status={event.level} />
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>

      {/* Version history */}
      {versions.data && versions.data.length > 1 ? (
        <SectionCard title={t('recordDoc.history')} description={t('recordDoc.historyBody')}>
          <ol className="space-y-2">
            {versions.data.map((version) => (
              <li key={version.id} className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-line px-3 py-2 text-sm">
                <span className="font-medium text-ink">v{version.version}</span>
                <span className="text-caption text-ink-soft">
                  {version.extraction_source} · {version.model_used ?? t('common.unknown')} · {version.created_at.slice(0, 16).replace('T', ' ')}
                </span>
                {version.is_current ? <span className="badge badge-success">{t('recordDoc.current')}</span> : null}
              </li>
            ))}
          </ol>
        </SectionCard>
      ) : null}

      <EditRecordModal
        open={editOpen}
        record={record}
        onClose={() => setEditOpen(false)}
        onSaved={() => {
          setEditOpen(false)
          detail.reload()
        }}
      />

      {extraction ? (
        <CorrectExtractionModal
          open={correctOpen}
          recordId={id}
          extraction={extraction}
          onClose={() => setCorrectOpen(false)}
          onSaved={() => {
            setCorrectOpen(false)
            detail.reload()
            versions.reload()
          }}
        />
      ) : null}

      <ConfirmDialog
        open={deleteOpen}
        title={t('recordDoc.deleteTitle')}
        body={t('recordDoc.deleteBody')}
        confirmLabel={t('common.delete')}
        tone="danger"
        busy={deleting}
        onConfirm={removeRecord}
        onClose={() => setDeleteOpen(false)}
      />

      <Modal
        open={summaryOpen}
        onClose={() => setSummaryOpen(false)}
        title={t('recordDoc.summary')}
        size="lg"
        footer={
          <>
            <label className="mr-auto flex items-center gap-2 text-sm text-ink-soft">
              PDF
              <select
                className="input min-h-9 w-auto py-1 text-sm"
                value={pdfLang}
                onChange={(event) => setPdfLang(event.target.value as 'en' | 'bn')}
                aria-label={t('recordDoc.pdfLanguage')}
              >
                <option value="en">English</option>
                <option value="bn">বাংলা</option>
              </select>
            </label>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() =>
                downloadFile(
                  `/api/v1/discharges/${id}/summary.pdf?lang=${pdfLang}`,
                  `discharge-summary-${pdfLang}.pdf`,
                ).catch((err) => toast.error(errorText(err)))
              }
            >
              <Download className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.downloadPdf')}
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() =>
                openFile(`/api/v1/discharges/${id}/summary.pdf?lang=${pdfLang}`, 'discharge-summary.pdf').catch(
                  (err) => toast.error(errorText(err)),
                )
              }
            >
              <Printer className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.print')}
            </button>
          </>
        }
      >
        {summary ? (
          <div className="space-y-4 text-sm">
            <div>
              <p className="text-caption text-ink-soft">{t('recordDoc.patient')}</p>
              <p className="font-semibold text-ink">{summary.patient.name}</p>
              <p className="text-ink-soft">
                {[summary.patient.hospital_name, summary.patient.discharged_on].filter(Boolean).join(' · ')}
              </p>
            </div>
            {summary.diagnosis ? (
              <div>
                <p className="text-caption text-ink-soft">{t('recordDoc.diagnosis')}</p>
                <p className="text-ink">{summary.diagnosis}</p>
              </div>
            ) : null}
            {summary.medications.length ? (
              <div>
                <p className="text-caption text-ink-soft">{t('nav.medications')}</p>
                <ul className="list-disc pl-5 text-ink">
                  {summary.medications.map((med) => (
                    <li key={med.name}>
                      {med.name} {[med.dosage_text, med.frequency_text].filter(Boolean).join(' · ')}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {summary.follow_ups.length ? (
              <div>
                <p className="text-caption text-ink-soft">{t('nav.followups')}</p>
                <ul className="list-disc pl-5 text-ink">
                  {summary.follow_ups.map((item) => (
                    <li key={item.scheduled_date + (item.purpose ?? '')}>
                      {item.scheduled_date} {item.purpose ?? ''}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {summary.warnings.length ? (
              <div className="rounded-control bg-warning-soft p-3 text-warning">
                <p className="text-caption font-semibold">{t('nav.warnings')}</p>
                <ul className="mt-1 list-disc pl-5">
                  {summary.warnings.map((warning, index) => (
                    <li key={index}>
                      {warning.title} ({warning.level})
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {summary.explanation_en ? <p className="text-ink-soft">{summary.explanation_en}</p> : null}
            {summary.explanation_bn ? <p className="text-ink-soft" lang="bn">{summary.explanation_bn}</p> : null}
            <p className="rounded-control bg-surface-sunken p-3 text-caption text-ink-soft">{summary.disclaimer}</p>
            <p className="text-caption text-ink-faint">{summary.generated_at.slice(0, 16).replace('T', ' ')}</p>
          </div>
        ) : (
          <LoadingState />
        )}
      </Modal>
    </div>
  )
}

function ExtractionLists({ extraction }: { extraction: Extraction }) {
  const t = useT()
  const groups: { title: string; items: { key: string; primary: string; secondary?: string; confidence?: number | null; span?: string | null }[] }[] = [
    {
      title: t('nav.medications'),
      items: (extraction.medications ?? []).map((med: ExtractedMedication, index) => ({
        key: `m-${index}`,
        primary: med.name,
        secondary: [med.dosage, med.frequency, med.duration, med.instructions].filter(Boolean).join(' · '),
        confidence: med.confidence,
        span: med.source_span,
      })),
    },
    {
      title: t('nav.followups'),
      items: (extraction.follow_ups ?? []).map((item: ExtractedFollowUp, index) => ({
        key: `f-${index}`,
        primary: item.date || t('common.notAvailable'),
        secondary: [item.hospital, item.doctor, item.purpose].filter(Boolean).join(' · '),
        confidence: item.confidence,
      })),
    },
    {
      title: t('recordDoc.investigations'),
      items: (extraction.investigations ?? []).map((item, index) => ({
        key: `i-${index}`,
        primary: item.name,
        secondary: [item.when, item.prep].filter(Boolean).join(' · '),
        confidence: item.confidence,
      })),
    },
    {
      title: t('recordDoc.instructions'),
      items: (extraction.instructions ?? []).map((item: ExtractedInstruction, index) => ({
        key: `n-${index}`,
        primary: item.text,
        confidence: item.confidence,
      })),
    },
    {
      title: t('recordDoc.warningSigns'),
      items: (extraction.warning_signs ?? []).map((item, index) => ({
        key: `w-${index}`,
        primary: item.text,
        secondary: item.level ?? undefined,
        confidence: item.confidence,
      })),
    },
  ].filter((group) => group.items.length > 0)

  if (!groups.length) return null

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {groups.map((group) => (
        <div key={group.title}>
          <h3 className="mb-2 text-sm font-semibold text-ink">{group.title}</h3>
          <ul className="space-y-2">
            {group.items.map((item) => (
              <li key={item.key} className="rounded-control border border-line p-3">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-medium text-ink">{item.primary}</p>
                  {item.confidence != null ? (
                    <span className={`shrink-0 text-caption font-semibold tabular ${confidenceTone(item.confidence)}`}>
                      {Math.round(item.confidence * 100)}%
                    </span>
                  ) : null}
                </div>
                {item.secondary ? <p className="mt-0.5 text-caption text-ink-soft">{item.secondary}</p> : null}
                {item.span ? (
                  <p className="mt-1.5 border-l-2 border-line pl-2 text-caption italic text-ink-faint">
                    â€œ{item.span}â€
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  )
}

function EditRecordModal({
  open,
  record,
  onClose,
  onSaved,
}: {
  open: boolean
  record: DischargeRecord
  onClose: () => void
  onSaved: () => void
}) {
  const t = useT()
  const toast = useToast()
  const [title, setTitle] = useState(record.title ?? '')
  const [hospital, setHospital] = useState(record.hospital_name ?? '')
  const [admitted, setAdmitted] = useState(record.admitted_on ?? '')
  const [discharged, setDischarged] = useState(record.discharged_on ?? '')
  const [notes, setNotes] = useState(record.notes ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.patch(`/api/v1/discharges/${record.id}`, {
        title: title.trim() || null,
        hospital_name: hospital.trim() || null,
        admitted_on: admitted || null,
        discharged_on: discharged || null,
        notes: notes.trim() || null,
      })
      toast.success(t('records.updated'))
      onSaved()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={t('records.edit')}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={busy}>
            {t('common.cancel')}
          </button>
          <button type="submit" form="edit-record" className="btn btn-primary" disabled={busy}>
            {busy ? t('common.saving') : t('common.save')}
          </button>
        </>
      }
    >
      <form id="edit-record" onSubmit={submit} className="space-y-4">
        {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}
        <Field label={t('records.title')}>
          {(props) => <TextInput {...props} value={title} onChange={(event) => setTitle(event.target.value)} />}
        </Field>
        <Field label={t('records.hospital')}>
          {(props) => <TextInput {...props} value={hospital} onChange={(event) => setHospital(event.target.value)} />}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('records.admittedOn')}>
            {(props) => (
              <TextInput {...props} type="date" value={admitted} max={discharged || undefined} onChange={(event) => setAdmitted(event.target.value)} />
            )}
          </Field>
          <Field label={t('records.dischargedOnLabel')}>
            {(props) => (
              <TextInput {...props} type="date" value={discharged} min={admitted || undefined} onChange={(event) => setDischarged(event.target.value)} />
            )}
          </Field>
        </div>
        <Field label={t('records.notes')} optional>
          {(props) => (
            <textarea {...props} rows={3} className="input" value={notes} onChange={(event) => setNotes(event.target.value)} />
          )}
        </Field>
      </form>
    </Modal>
  )
}

function CorrectExtractionModal({
  open,
  recordId,
  extraction,
  onClose,
  onSaved,
}: {
  open: boolean
  recordId: string
  extraction: Extraction
  onClose: () => void
  onSaved: () => void
}) {
  const t = useT()
  const toast = useToast()
  const [patientName, setPatientName] = useState(extraction.patient_name ?? '')
  const [hospitalName, setHospitalName] = useState(extraction.hospital_name ?? '')
  const [dischargeDate, setDischargeDate] = useState(extraction.discharge_date ?? '')
  const [diagnosis, setDiagnosis] = useState(extraction.diagnosis ?? '')
  const [medications, setMedications] = useState<ExtractedMedication[]>(extraction.medications ?? [])
  const [followUps, setFollowUps] = useState<ExtractedFollowUp[]>(extraction.follow_ups ?? [])
  const [instructions, setInstructions] = useState<ExtractedInstruction[]>(extraction.instructions ?? [])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const updateMedication = (index: number, patch: Partial<ExtractedMedication>) =>
    setMedications((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)))

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.put(`/api/v1/discharges/${recordId}/extraction`, {
        patient_name: patientName || null,
        hospital_name: hospitalName || null,
        discharge_date: dischargeDate || null,
        diagnosis: diagnosis || null,
        medications,
        follow_ups: followUps,
        instructions,
      })
      toast.success(t('recordDoc.corrected'))
      onSaved()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={t('recordDoc.correct')}
      description={t('recordDoc.correctBody')}
      size="lg"
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={busy}>
            {t('common.cancel')}
          </button>
          <button type="button" className="btn btn-primary" onClick={save} disabled={busy}>
            {busy ? t('common.saving') : t('recordDoc.saveVersion')}
          </button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('recordDoc.patient')}>
            {(props) => <TextInput {...props} value={patientName} onChange={(event) => setPatientName(event.target.value)} />}
          </Field>
          <Field label={t('recordDoc.hospital')}>
            {(props) => <TextInput {...props} value={hospitalName} onChange={(event) => setHospitalName(event.target.value)} />}
          </Field>
          <Field label={t('recordDoc.dischargeDate')}>
            {(props) => <TextInput {...props} type="date" value={dischargeDate} onChange={(event) => setDischargeDate(event.target.value)} />}
          </Field>
          <Field label={t('recordDoc.diagnosis')}>
            {(props) => <TextInput {...props} value={diagnosis} onChange={(event) => setDiagnosis(event.target.value)} />}
          </Field>
        </div>

        <fieldset className="space-y-3">
          <legend className="mb-1 text-sm font-semibold text-ink">{t('nav.medications')}</legend>
          {medications.map((med, index) => (
            <div key={index} className="grid gap-2 rounded-control border border-line p-3 sm:grid-cols-2">
              <TextInput
                aria-label={t('recordDoc.medicineName')}
                placeholder={t('recordDoc.medicineName')}
                value={med.name}
                onChange={(event) => updateMedication(index, { name: event.target.value })}
              />
              <TextInput
                aria-label={t('recordDoc.dose')}
                placeholder={t('recordDoc.dose')}
                value={med.dosage ?? ''}
                onChange={(event) => updateMedication(index, { dosage: event.target.value })}
              />
              <TextInput
                aria-label={t('recordDoc.frequency')}
                placeholder={t('recordDoc.frequency')}
                value={med.frequency ?? ''}
                onChange={(event) => updateMedication(index, { frequency: event.target.value })}
              />
              <div className="flex gap-2">
                <TextInput
                  aria-label={t('recordDoc.duration')}
                  placeholder={t('recordDoc.duration')}
                  value={med.duration ?? ''}
                  onChange={(event) => updateMedication(index, { duration: event.target.value })}
                />
                <button
                  type="button"
                  className="btn btn-danger-quiet shrink-0 px-3"
                  onClick={() => setMedications((rows) => rows.filter((_, i) => i !== index))}
                  aria-label={t('common.delete')}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </div>
          ))}
          <button
            type="button"
            className="btn btn-secondary min-h-9"
            onClick={() => setMedications((rows) => [...rows, { name: '' }])}
          >
            <Plus className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.addMedicine')}
          </button>
        </fieldset>

        <fieldset className="space-y-3">
          <legend className="mb-1 text-sm font-semibold text-ink">{t('nav.followups')}</legend>
          {followUps.map((item, index) => (
            <div key={index} className="grid gap-2 rounded-control border border-line p-3 sm:grid-cols-3">
              <TextInput
                type="date"
                aria-label={t('recordDoc.followupDate')}
                value={item.date ?? ''}
                onChange={(event) =>
                  setFollowUps((rows) => rows.map((row, i) => (i === index ? { ...row, date: event.target.value || null } : row)))
                }
              />
              <TextInput
                aria-label={t('recordDoc.doctor')}
                placeholder={t('recordDoc.doctor')}
                value={item.doctor ?? ''}
                onChange={(event) =>
                  setFollowUps((rows) => rows.map((row, i) => (i === index ? { ...row, doctor: event.target.value } : row)))
                }
              />
              <div className="flex gap-2">
                <TextInput
                  aria-label={t('recordDoc.purpose')}
                  placeholder={t('recordDoc.purpose')}
                  value={item.purpose ?? ''}
                  onChange={(event) =>
                    setFollowUps((rows) => rows.map((row, i) => (i === index ? { ...row, purpose: event.target.value } : row)))
                  }
                />
                <button
                  type="button"
                  className="btn btn-danger-quiet shrink-0 px-3"
                  onClick={() => setFollowUps((rows) => rows.filter((_, i) => i !== index))}
                  aria-label={t('common.delete')}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </div>
          ))}
          <button
            type="button"
            className="btn btn-secondary min-h-9"
            onClick={() => setFollowUps((rows) => [...rows, {}])}
          >
            <Plus className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.addFollowup')}
          </button>
          <p className="text-caption text-ink-soft">{t('recordDoc.dateRule')}</p>
        </fieldset>

        <fieldset className="space-y-3">
          <legend className="mb-1 text-sm font-semibold text-ink">{t('recordDoc.instructions')}</legend>
          {instructions.map((item, index) => (
            <div key={index} className="flex gap-2">
              <TextInput
                aria-label={t('recordDoc.instruction')}
                value={item.text}
                onChange={(event) =>
                  setInstructions((rows) => rows.map((row, i) => (i === index ? { ...row, text: event.target.value } : row)))
                }
              />
              <button
                type="button"
                className="btn btn-danger-quiet shrink-0 px-3"
                onClick={() => setInstructions((rows) => rows.filter((_, i) => i !== index))}
                aria-label={t('common.delete')}
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          ))}
          <button
            type="button"
            className="btn btn-secondary min-h-9"
            onClick={() => setInstructions((rows) => [...rows, { text: '' }])}
          >
            <Plus className="h-4 w-4" aria-hidden="true" /> {t('recordDoc.addInstruction')}
          </button>
        </fieldset>
      </div>
    </Modal>
  )
}

interface DifferentialResult {
  suggestions: {
    diagnosis: string
    description: string | null
    symptoms_in_common: string[]
    symptoms_not_in_common: string[]
  }[]
  provider: string
  reviewed: boolean
  disclaimer: string
  record_id: string | null
  generated_at: string
}

function DifferentialDiagnosisCard({
  recordId,
  extraction,
}: {
  recordId: string
  extraction: Extraction | null
}) {
  const t = useT()
  const [text, setText] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<DifferentialResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  const defaultText = [
    extraction?.diagnosis ? `Diagnosis: ${extraction.diagnosis}` : '',
    ...(extraction?.instructions ?? []).map((item) => item.text),
    ...(extraction?.warning_signs ?? []).map((item) => item.text),
  ]
    .filter(Boolean)
    .join('\n')
  const description = text ?? defaultText

  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      const response = await api.post<DifferentialResult>(
        '/api/v1/clinical/differential-diagnosis',
        { description, record_id: recordId },
      )
      setResult(response)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <SectionCard title={t('dx.title')} description={t('dx.body')}>
      <div className="space-y-4">
        <Field label={t('dx.description')} hint={t('dx.hint')}>
          {(props) => (
            <textarea
              {...props}
              rows={5}
              className="input"
              value={description}
              onChange={(event) => setText(event.target.value)}
              placeholder={t('dx.placeholder')}
            />
          )}
        </Field>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn btn-primary" onClick={run} disabled={busy || description.trim().length < 10}>
            {busy ? t('dx.running') : t('dx.run')}
          </button>
          <span className="badge badge-warning">{t('dx.unreviewed')}</span>
        </div>

        {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

        {result ? (
          <div className="space-y-3" aria-live="polite">
            <h3 className="text-sm font-semibold text-ink">{t('dx.suggestions')}</h3>
            {result.suggestions.length === 0 ? (
              <p className="text-sm text-ink-soft">{t('dx.empty')}</p>
            ) : (
              <ol className="space-y-2">
                {result.suggestions.map((suggestion, index) => (
                  <li key={`${suggestion.diagnosis}-${index}`} className="rounded-control border border-line p-3">
                    <p className="text-sm font-semibold text-ink">
                      {index + 1}. {suggestion.diagnosis}
                    </p>
                    {suggestion.description ? (
                      <p className="mt-0.5 text-sm text-ink-soft">{suggestion.description}</p>
                    ) : null}
                    {suggestion.symptoms_in_common.length ? (
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {suggestion.symptoms_in_common.map((symptom) => (
                          <span key={symptom} className="badge badge-neutral">
                            {symptom}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </li>
                ))}
              </ol>
            )}
            <p className="text-caption text-ink-faint">{t('dx.provider', { provider: result.provider })}</p>
            <p className="rounded-control bg-warning-soft p-3 text-caption text-warning">{result.disclaimer}</p>
          </div>
        ) : null}
      </div>
    </SectionCard>
  )
}

