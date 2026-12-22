import { useEffect, useRef, useState } from 'react'
import {
  ArrowDown,
  ArrowUp,
  Camera,
  CameraOff,
  Check,
  FileText,
  FileUp,
  Loader2,
  RotateCcw,
  ScanLine,
  Trash2,
  TriangleAlert,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { EmptyState, ErrorState, InlineNotice } from '../components/ui/feedback'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { useToast } from '../components/ui/toast'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { ScanResponse } from '../types/api'

interface Page {
  id: string
  file: File
  previewUrl: string | null
}

const MAX_PAGES = 10
const ACCEPT = 'application/pdf,image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif,.webp'

export default function Scan() {
  const t = useT()
  const toast = useToast()
  const navigate = useNavigate()
  usePageTitle(`${t('scan.title')} - DischargeBridge BD`)

  const [pages, setPages] = useState<Page[]>([])
  const [cameraOn, setCameraOn] = useState(false)
  const [cameraError, setCameraError] = useState<string | null>(null)
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<ScanResponse | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [confirmed, setConfirmed] = useState<number | null>(null)
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const stopCamera = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    setCameraOn(false)
  }

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    pages.forEach((page) => page.previewUrl && URL.revokeObjectURL(page.previewUrl))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const addFile = (file: File) => {
    if (pages.length >= MAX_PAGES) {
      toast.error(t('scan.tooMany', { max: MAX_PAGES }))
      return
    }
    const allowed = ['application/pdf', 'image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif']
    if (!allowed.includes(file.type)) {
      toast.error(t('scan.badType'))
      return
    }
    setPages((current) => [
      ...current,
      {
        id: `${file.name}-${file.size}-${Date.now()}-${Math.random()}`,
        file,
        previewUrl: file.type.startsWith('image/') ? URL.createObjectURL(file) : null,
      },
    ])
  }

  const startCamera = async () => {
    setCameraError(null)
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError(t('scan.cameraUnsupported'))
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } },
        audio: false,
      })
      streamRef.current = stream
      setCameraOn(true)
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }
    } catch {
      setCameraError(t('scan.cameraDenied'))
    }
  }

  const capture = () => {
    const video = videoRef.current
    if (!video || !video.videoWidth) return
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d')?.drawImage(video, 0, 0)
    canvas.toBlob(
      (blob) => {
        if (!blob) return
        const file = new File([blob], `page-${Date.now()}.jpg`, { type: 'image/jpeg' })
        addFile(file)
        toast.success(t('scan.pageAdded'))
      },
      'image/jpeg',
      0.92,
    )
  }

  const removePage = (id: string) => {
    setPages((current) => {
      const page = current.find((item) => item.id === id)
      if (page?.previewUrl) URL.revokeObjectURL(page.previewUrl)
      return current.filter((item) => item.id !== id)
    })
  }

  const move = (index: number, direction: -1 | 1) => {
    setPages((current) => {
      const next = [...current]
      const target = index + direction
      if (target < 0 || target >= next.length) return current
      ;[next[index], next[target]] = [next[target], next[index]]
      return next
    })
  }

  const read = async () => {
    setProcessing(true)
    setError(null)
    try {
      const form = new FormData()
      pages.forEach((page) => form.append('files', page.file))
      const response = await api.post<ScanResponse>('/api/v1/scanner/scan', form)
      setResult(response)
      stopCamera()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setProcessing(false)
    }
  }

  const confirm = async () => {
    if (!result) return
    setConfirming(true)
    try {
      const response = await api.post<{ created: Record<string, number> }>(
        `/api/v1/discharges/${result.record_id}/extraction/confirm`,
      )
      const total = Object.values(response.created).reduce((sum, value) => sum + value, 0)
      setConfirmed(total)
      toast.success(t('scan.confirmed', { count: total }))
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setConfirming(false)
    }
  }

  const startOver = () => {
    setResult(null)
    setConfirmed(null)
    setError(null)
    setPages([])
  }

  if (result) {
    const data = result.result
    return (
      <div className="space-y-6">
        <PageHeader title={t('scan.resultTitle')} subtitle={t('scan.resultBody')} />

        <InlineNotice tone="warning">{t('scan.aiNotice')}</InlineNotice>

        <SectionCard title={t('scan.patientInfo')}>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            {[
              [t('scan.patientName'), data.patient_name],
              [t('records.hospital'), data.hospital_name],
              [t('scan.department'), data.department],
              [t('scan.clinician'), data.clinician_name],
              [t('scan.admission'), data.admission_date],
              [t('scan.dischargeDate'), data.discharge_date],
            ].map(([label, value]) => (
              <div key={label as string}>
                <dt className="text-caption text-ink-soft">{label}</dt>
                <dd className="font-medium text-ink">{(value as string) || t('common.notAvailable')}</dd>
              </div>
            ))}
          </dl>
          {data.diagnosis ? (
            <div className="mt-4 rounded-control bg-surface-sunken p-3">
              <p className="text-caption text-ink-soft">{t('scan.diagnosis')}</p>
              <p className="text-sm text-ink">{data.diagnosis}</p>
            </div>
          ) : null}
        </SectionCard>

        <SectionCard title={t('scan.medicines')} description={t('scan.medicinesBody')}>
          {data.medications.length === 0 ? (
            <p className="text-sm text-ink-soft">{t('common.none')}</p>
          ) : (
            <ul className="divide-y divide-line">
              {data.medications.map((medication, index) => (
                <li key={index} className="py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-medium text-ink">
                      {medication.name} {medication.strength ? `· ${medication.strength}` : ''}
                    </p>
                    <span className={`badge ${medication.verification_status === 'clear' ? 'badge-success' : 'badge-warning'}`}>
                      {t(`scan.status.${medication.verification_status}`)}
                    </span>
                  </div>
                  <p className="text-sm text-ink-soft">
                    {[medication.dosage, medication.route, medication.frequency, medication.duration]
                      .filter(Boolean)
                      .join(' · ') || t('scan.noDose')}
                  </p>
                  {medication.source_text ? (
                    <p className="mt-1 border-l-2 border-line pl-2 text-caption italic text-ink-faint">
                      “{medication.source_text}”
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <div className="grid gap-6 lg:grid-cols-2">
          <SectionCard title={t('scan.followups')}>
            {data.follow_ups.length === 0 ? (
              <p className="text-sm text-ink-soft">{t('common.none')}</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {data.follow_ups.map((item, index) => (
                  <li key={index} className="rounded-control border border-line p-3">
                    <p className="font-medium text-ink">{item.date || t('scan.noDate')}</p>
                    <p className="text-ink-soft">
                      {[item.department, item.clinician, item.instructions].filter(Boolean).join(' · ')}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>

          <SectionCard title={t('scan.instructions')}>
            {data.recovery_instructions.length === 0 ? (
              <p className="text-sm text-ink-soft">{t('common.none')}</p>
            ) : (
              <ul className="list-disc space-y-1 pl-5 text-sm text-ink">
                {data.recovery_instructions.map((item, index) => (
                  <li key={index}>{item.instruction}</li>
                ))}
              </ul>
            )}
          </SectionCard>
        </div>

        {data.warning_signs.length ? (
          <SectionCard title={t('scan.warnings')}>
            <ul className="list-disc space-y-1 pl-5 text-sm text-ink">
              {data.warning_signs.map((item, index) => (
                <li key={index}>{item.text}</li>
              ))}
            </ul>
            <p className="mt-2 text-caption text-ink-soft">{t('scan.warningsNote')}</p>
          </SectionCard>
        ) : null}

        {data.uncertain_items.length ? (
          <SectionCard title={t('scan.uncertain')}>
            <ul className="space-y-2 text-sm">
              {data.uncertain_items.map((item, index) => (
                <li key={index} className="flex items-start gap-2 rounded-control bg-warning-soft p-3 text-warning">
                  <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    <strong>{item.field}</strong>
                    {item.extracted_text ? `: “${item.extracted_text}”` : ''} - {item.reason_for_uncertainty}
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-caption text-ink-soft">{t('scan.checkOriginal')}</p>
          </SectionCard>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {confirmed === null ? (
            <button type="button" className="btn btn-primary" onClick={confirm} disabled={confirming}>
              <Check className="h-4 w-4" aria-hidden="true" />
              {confirming ? t('common.saving') : t('scan.confirm')}
            </button>
          ) : (
            <Link to="/app" className="btn btn-primary">
              {t('scan.goToday')}
            </Link>
          )}
          <Link to={`/app/records/${result.record_id}`} className="btn btn-secondary">
            {t('scan.openRecord')}
          </Link>
          <button type="button" className="btn btn-ghost" onClick={startOver}>
            <RotateCcw className="h-4 w-4" aria-hidden="true" /> {t('scan.newScan')}
          </button>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => navigate(`/app/records/${result.record_id}`)}
          >
            {t('common.next')}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader title={t('scan.title')} subtitle={t('scan.subtitle')} />

      <SectionCard title={t('scan.captureTitle')} description={t('scan.captureBody')}>
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {!cameraOn ? (
              <button type="button" className="btn btn-primary" onClick={startCamera}>
                <Camera className="h-4 w-4" aria-hidden="true" /> {t('scan.startCamera')}
              </button>
            ) : (
              <>
                <button type="button" className="btn btn-primary" onClick={capture}>
                  <Camera className="h-4 w-4" aria-hidden="true" /> {t('scan.capture')}
                </button>
                <button type="button" className="btn btn-secondary" onClick={stopCamera}>
                  <CameraOff className="h-4 w-4" aria-hidden="true" /> {t('scan.stopCamera')}
                </button>
              </>
            )}
            <button type="button" className="btn btn-secondary" onClick={() => fileInputRef.current?.click()}>
              <FileUp className="h-4 w-4" aria-hidden="true" /> {t('scan.upload')}
            </button>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept={ACCEPT}
              className="sr-only"
              onChange={(event) => {
                Array.from(event.target.files ?? []).forEach(addFile)
                event.target.value = ''
              }}
            />
          </div>
          <p className="text-caption text-ink-soft">{t('scan.uploadHint')}</p>

          {cameraError ? (
            <InlineNotice tone="warning">
              {cameraError} {t('scan.cameraFallback')}
            </InlineNotice>
          ) : null}

          <div className={cameraOn ? 'overflow-hidden rounded-card border border-line bg-ink' : 'hidden'}>
            <video ref={videoRef} playsInline muted className="mx-auto max-h-80 w-full object-contain" aria-label={t('scan.cameraPreview')} />
          </div>

          {pages.length === 0 ? (
            <EmptyState
              icon={<ScanLine className="h-8 w-8" />}
              title={t('scan.noPages')}
              body={t('scan.noPagesBody')}
            />
          ) : (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-ink">
                {t('scan.pagesTitle', { count: pages.length })}
              </h3>
              <ol className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {pages.map((page, index) => (
                  <li key={page.id} className="rounded-control border border-line p-2">
                    <div className="mb-2 grid h-28 place-items-center overflow-hidden rounded bg-surface-sunken">
                      {page.previewUrl ? (
                        <img src={page.previewUrl} alt={t('scan.pageAlt', { number: index + 1 })} className="h-full w-full object-cover" />
                      ) : (
                        <FileText className="h-8 w-8 text-ink-faint" aria-hidden="true" />
                      )}
                    </div>
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-caption text-ink-soft">
                        {t('scan.page')} {index + 1}
                      </span>
                      <div className="flex">
                        <button type="button" className="btn btn-ghost min-h-8 px-1.5" onClick={() => move(index, -1)} disabled={index === 0} aria-label={t('scan.moveUp')}>
                          <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button type="button" className="btn btn-ghost min-h-8 px-1.5" onClick={() => move(index, 1)} disabled={index === pages.length - 1} aria-label={t('scan.moveDown')}>
                          <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button type="button" className="btn btn-danger-quiet min-h-8 px-1.5" onClick={() => removePage(page.id)} aria-label={t('common.delete')}>
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {error ? <ErrorState title={t('scan.failed')} message={error} onRetry={read} retryLabel={t('common.retry')} /> : null}

          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className="btn btn-primary min-h-11 px-5" onClick={read} disabled={processing || pages.length === 0}>
              {processing ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <ScanLine className="h-4 w-4" aria-hidden="true" />}
              {processing ? t('scan.reading') : t('scan.read')}
            </button>
            {processing ? <p className="text-sm text-ink-soft" aria-live="polite">{t('scan.readingBody')}</p> : null}
          </div>
        </div>
      </SectionCard>

      <p className="rounded-control bg-info-soft px-4 py-3 text-sm text-info">{t('scan.privacyNote')}</p>
    </div>
  )
}
