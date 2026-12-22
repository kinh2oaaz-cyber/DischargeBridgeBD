import { useEffect, useState } from 'react'
import { QrCode, Copy, RefreshCw, ShieldOff } from 'lucide-react'
import QRCode from 'qrcode'
import { EmptyState, LoadingState } from '../components/ui/feedback'
import { Field, Textarea, TextInput } from '../components/ui/form'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { ConfirmDialog } from '../components/ui/overlay'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { EmergencyAccessEvent, EmergencyCard, EmergencyCardPreview, Page } from '../types/api'

const FIELD_KEYS = [
  'name',
  'blood_group',
  'emergency_contact',
  'medications',
  'discharge',
  'instructions',
] as const

type FieldKey = (typeof FIELD_KEYS)[number]

export default function EmergencyCardPage() {
  const t = useT()
  const toast = useToast()
  usePageTitle(`${t('nav.emergencyCard')} - DischargeBridge BD`)

  const card = useAsync(() => api.get<EmergencyCard>('/api/v1/emergency-cards/me').catch(() => null), [])
  const preview = useAsync(
    () => api.get<EmergencyCardPreview>('/api/v1/emergency-cards/me/preview').catch(() => null),
    [card.data],
  )
  const log = useAsync(() => api.get<Page<EmergencyAccessEvent>>('/api/v1/emergency-cards/me/access-log').catch(() => null), [card.data])

  const [fields, setFields] = useState<FieldKey[]>([...FIELD_KEYS])
  const [instructions, setInstructions] = useState('')
  const [token, setToken] = useState<string | null>(null)
  const [qr, setQr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirmRevoke, setConfirmRevoke] = useState(false)

  useEffect(() => {
    if (card.data) {
      setFields((card.data.fields as FieldKey[]) ?? [...FIELD_KEYS])
      setInstructions(card.data.instructions ?? '')
    }
  }, [card.data])

  const link = token ? `${window.location.origin}/emergency-card/${token}` : null

  useEffect(() => {
    if (!link) {
      setQr(null)
      return
    }
    QRCode.toDataURL(link, { width: 320, margin: 1, color: { dark: '#1f2a26', light: '#ffffff' } })
      .then(setQr)
      .catch(() => setQr(null))
  }, [link])

  const save = async () => {
    setBusy(true)
    try {
      const saved = await api.put<EmergencyCard>('/api/v1/emergency-cards/me', { fields, instructions: instructions.trim() || null })
      setToken(saved.link_token)
      toast.success(t('qr.saved'))
      card.reload()
      preview.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const regenerate = async () => {
    setBusy(true)
    try {
      const saved = await api.post<EmergencyCard>('/api/v1/emergency-cards/me/regenerate')
      setToken(saved.link_token)
      toast.success(t('qr.regenerated'))
      card.reload()
      log.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const revoke = async () => {
    setBusy(true)
    try {
      await api.post('/api/v1/emergency-cards/me/revoke')
      setToken(null)
      setConfirmRevoke(false)
      toast.success(t('qr.revoked'))
      card.reload()
      log.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const copy = async () => {
    if (!link) return
    try {
      await navigator.clipboard.writeText(link)
      toast.success(t('qr.copied'))
    } catch {
      toast.error(t('qr.copyFailed'))
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title={t('nav.emergencyCard')} subtitle={t('qr.subtitle')} />

      <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
        <SectionCard title={t('qr.settings')} description={t('qr.settingsBody')}>
          <div className="space-y-4">
            <fieldset>
              <legend className="label">{t('qr.fields')}</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {FIELD_KEYS.map((key) => (
                  <label key={key} className="flex items-center gap-2 rounded-control border border-line px-3 py-2 text-sm">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-[var(--color-primary)]"
                      checked={fields.includes(key)}
                      onChange={(event) =>
                        setFields((current) =>
                          event.target.checked ? [...current, key] : current.filter((item) => item !== key),
                        )
                      }
                    />
                    {t(`qr.field.${key}`)}
                  </label>
                ))}
              </div>
            </fieldset>

            <Field label={t('qr.instructions')} hint={t('qr.instructionsHint')} optional>
              {(props) => (
                <Textarea {...props} rows={3} value={instructions} onChange={(event) => setInstructions(event.target.value)} maxLength={1000} />
              )}
            </Field>

            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn-primary" onClick={save} disabled={busy || fields.length === 0}>
                {busy ? t('common.saving') : card.data ? t('common.save') : t('qr.generate')}
              </button>
              {card.data?.is_active ? (
                <button type="button" className="btn btn-secondary" onClick={regenerate} disabled={busy}>
                  <RefreshCw className="h-4 w-4" aria-hidden="true" /> {t('qr.regenerate')}
                </button>
              ) : null}
              {card.data?.is_active ? (
                <button type="button" className="btn btn-danger-quiet" onClick={() => setConfirmRevoke(true)} disabled={busy}>
                  <ShieldOff className="h-4 w-4" aria-hidden="true" /> {t('qr.revoke')}
                </button>
              ) : null}
            </div>

            {card.data ? (
              <div className="flex flex-wrap items-center gap-3 rounded-control bg-surface-sunken p-3 text-sm">
                <StatusBadge status={card.data.is_active ? 'active' : 'revoked'} />
                <span className="text-ink-soft">{t('qr.accessCount', { count: card.data.access_count })}</span>
                {card.data.last_accessed_at ? (
                  <span className="text-caption text-ink-faint">{t('qr.lastAccess', { date: card.data.last_accessed_at.slice(0, 16).replace('T', ' ') })}</span>
                ) : null}
              </div>
            ) : null}
          </div>
        </SectionCard>

        <SectionCard title={t('qr.codeTitle')} description={t('qr.codeBody')}>
          {token && link ? (
            <div className="space-y-3">
              <div className="flex justify-center rounded-control border border-line bg-white p-4">
                {qr ? <img src={qr} alt={t('qr.qrAlt')} className="h-56 w-56" /> : <div className="skeleton h-56 w-56" />}
              </div>
              <div className="flex gap-2">
                <TextInput readOnly value={link} aria-label={t('qr.link')} onFocus={(event) => event.target.select()} />
                <button type="button" className="btn btn-secondary shrink-0" onClick={copy}>
                  <Copy className="h-4 w-4" aria-hidden="true" /> {t('qr.copy')}
                </button>
              </div>
              <p className="rounded-control bg-warning-soft p-3 text-caption text-warning">{t('qr.showOnce')}</p>
            </div>
          ) : (
            <EmptyState
              icon={<QrCode className="h-8 w-8" />}
              title={t('qr.noCode')}
              body={t('qr.noCodeBody')}
            />
          )}
        </SectionCard>
      </div>

      <SectionCard title={t('qr.previewTitle')} description={t('qr.previewBody')}>
        {preview.loading ? (
          <LoadingState />
        ) : !preview.data ? (
          <EmptyState title={t('qr.noPreview')} body={t('qr.noPreviewBody')} />
        ) : (
          <div className="space-y-3 text-sm">
            {preview.data.name ? <p><span className="text-ink-soft">{t('qr.field.name')}:</span> <span className="font-medium text-ink">{preview.data.name}</span></p> : null}
            {preview.data.blood_group ? <p><span className="text-ink-soft">{t('qr.field.blood_group')}:</span> <span className="font-medium text-ink">{preview.data.blood_group}</span></p> : null}
            {preview.data.emergency_contact ? (
              <p>
                <span className="text-ink-soft">{t('qr.field.emergency_contact')}:</span>{' '}
                <span className="font-medium text-ink">{preview.data.emergency_contact.name}</span>
                {preview.data.emergency_contact.phone ? <span className="text-ink-soft"> · {preview.data.emergency_contact.phone}</span> : null}
              </p>
            ) : null}
            {preview.data.medications.length ? (
              <div>
                <p className="text-ink-soft">{t('qr.field.medications')}:</p>
                <ul className="mt-1 list-disc pl-5 text-ink">
                  {preview.data.medications.map((med) => (
                    <li key={med.name}>
                      {med.name} {[med.dosage, med.frequency, med.times.join(', ')].filter(Boolean).join(' · ')}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {preview.data.discharge ? (
              <p>
                <span className="text-ink-soft">{t('qr.field.discharge')}:</span>{' '}
                {[preview.data.discharge.hospital_name, preview.data.discharge.discharged_on, preview.data.discharge.title].filter(Boolean).join(' · ')}
              </p>
            ) : null}
            {preview.data.instructions ? (
              <p>
                <span className="text-ink-soft">{t('qr.field.instructions')}:</span> {preview.data.instructions}
              </p>
            ) : null}
            <p className="rounded-control bg-surface-sunken p-3 text-caption text-ink-soft">{preview.data.disclaimer}</p>
          </div>
        )}
      </SectionCard>

      <SectionCard title={t('qr.accessLog')} description={t('qr.accessLogBody')}>
        {log.loading ? (
          <LoadingState />
        ) : !log.data?.items.length ? (
          <p className="text-sm text-ink-soft">{t('qr.noAccess')}</p>
        ) : (
          <ul className="divide-y divide-line">
            {log.data.items.map((event) => (
              <li key={event.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <span className="text-ink">{event.action}</span>
                <span className="text-caption text-ink-soft">
                  {event.created_at.slice(0, 16).replace('T', ' ')} · {event.ip_address ?? '–'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      <ConfirmDialog
        open={confirmRevoke}
        title={t('qr.revokeTitle')}
        body={t('qr.revokeBody')}
        confirmLabel={t('qr.revoke')}
        tone="danger"
        busy={busy}
        onConfirm={revoke}
        onClose={() => setConfirmRevoke(false)}
      />
    </div>
  )
}
