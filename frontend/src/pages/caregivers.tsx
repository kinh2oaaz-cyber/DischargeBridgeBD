import { useState } from 'react'
import { Eye, UserPlus, Users } from 'lucide-react'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, TextInput } from '../components/ui/form'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { Modal } from '../components/ui/overlay'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { AccessLogEntry, Consent, ConsentScope } from '../types/api'

const SCOPES: ConsentScope[] = ['discharges', 'medications', 'followups', 'tasks', 'guides']

interface AccessLogPage {
  items: AccessLogEntry[]
  total: number
  page: number
  page_size: number
}

export default function Caregivers() {
  const t = useT()
  const toast = useToast()
  const { user } = useAuth()
  usePageTitle(`${t('nav.caregivers')} - DischargeBridge BD`)

  const isPatient = user?.role === 'patient'
  const [direction, setDirection] = useState<'outgoing' | 'incoming'>(isPatient ? 'outgoing' : 'incoming')
  const [inviteOpen, setInviteOpen] = useState(false)
  const [email, setEmail] = useState('')
  const [scopes, setScopes] = useState<ConsentScope[]>(['discharges', 'medications', 'followups'])
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [inviteError, setInviteError] = useState<string | null>(null)
  const [logOpen, setLogOpen] = useState(false)

  const consents = useAsync(() => api.get<Consent[]>(`/api/v1/consents?direction=${direction}`), [direction])
  const accessLog = useAsync(
    () => (logOpen && user ? api.get<AccessLogPage>(`/api/v1/consents/${user.id}/access-log`) : Promise.resolve(null)),
    [logOpen, user?.id],
  )

  const invite = async () => {
    setBusy(true)
    setInviteError(null)
    try {
      await api.post('/api/v1/consents', {
        caregiver_email: email.trim(),
        scopes,
        note: note.trim() || undefined,
      })
      toast.success(t('caregivers.invited'))
      setInviteOpen(false)
      setEmail('')
      setNote('')
      consents.reload()
    } catch (err) {
      setInviteError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const respond = async (consent: Consent, action: 'accept' | 'decline' | 'revoke') => {
    try {
      await api.post(`/api/v1/consents/${consent.id}/${action}`)
      toast.success(t('caregivers.updated'))
      consents.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('nav.caregivers')}
        subtitle={t('caregivers.subtitle')}
        actions={
          <>
            {isPatient ? (
              <button type="button" className="btn btn-primary" onClick={() => setInviteOpen(true)}>
                <UserPlus className="h-4 w-4" aria-hidden="true" /> {t('caregivers.invite')}
              </button>
            ) : null}
            {isPatient ? (
              <button type="button" className="btn btn-secondary" onClick={() => setLogOpen(true)}>
                <Eye className="h-4 w-4" aria-hidden="true" /> {t('caregivers.accessLog')}
              </button>
            ) : null}
          </>
        }
      />

      <div className="flex gap-2" role="group" aria-label={t('caregivers.direction')}>
        {(['outgoing', 'incoming'] as const).map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={direction === value}
            onClick={() => setDirection(value)}
            className={direction === value ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
          >
            {value === 'outgoing' ? t('caregivers.outgoing') : t('caregivers.incoming')}
          </button>
        ))}
      </div>

      <SectionCard>
        {consents.loading ? (
          <LoadingState />
        ) : consents.error ? (
          <ErrorState title={t('common.errorTitle')} message={errorText(consents.error)} onRetry={consents.reload} retryLabel={t('common.retry')} />
        ) : !consents.data?.length ? (
          <EmptyState
            icon={<Users className="h-8 w-8" />}
            title={direction === 'outgoing' ? t('caregivers.emptyOutgoing') : t('caregivers.emptyIncoming')}
            body={direction === 'outgoing' ? t('caregivers.emptyOutgoingBody') : t('caregivers.emptyIncomingBody')}
          />
        ) : (
          <ul className="divide-y divide-line">
            {consents.data.map((consent) => {
              const other = direction === 'outgoing' ? consent.caregiver : consent.patient
              return (
                <li key={consent.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink">{other.full_name}</p>
                    <p className="text-caption text-ink-soft">{consent.scopes.join(' · ')}</p>
                    {consent.note ? <p className="mt-0.5 text-caption text-ink-faint">â€œ{consent.note}â€</p> : null}
                    <p className="mt-0.5 text-caption text-ink-faint">
                      {consent.granted_at ? t('caregivers.since', { date: consent.granted_at.slice(0, 10) }) : consent.created_at.slice(0, 10)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={consent.status} />
                    {consent.status === 'pending' && direction === 'incoming' ? (
                      <>
                        <button type="button" className="btn btn-primary min-h-9 px-3" onClick={() => respond(consent, 'accept')}>
                          {t('caregivers.accept')}
                        </button>
                        <button type="button" className="btn btn-secondary min-h-9 px-3" onClick={() => respond(consent, 'decline')}>
                          {t('caregivers.decline')}
                        </button>
                      </>
                    ) : null}
                    {consent.status !== 'revoked' && direction === 'outgoing' ? (
                      <button type="button" className="btn btn-danger-quiet min-h-9 px-3" onClick={() => respond(consent, 'revoke')}>
                        {t('caregivers.revoke')}
                      </button>
                    ) : null}
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </SectionCard>

      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title={t('caregivers.invite')}
        description={t('caregivers.inviteBody')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setInviteOpen(false)} disabled={busy}>
              {t('common.cancel')}
            </button>
            <button type="button" className="btn btn-primary" onClick={invite} disabled={busy || !email.trim() || scopes.length === 0}>
              {busy ? t('common.saving') : t('caregivers.sendInvite')}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          {inviteError ? <InlineNotice tone="danger">{inviteError}</InlineNotice> : null}
          <Field label={t('caregivers.email')} hint={t('caregivers.emailHint')}>
            {(props) => (
              <TextInput {...props} type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="caregiver@example.com" />
            )}
          </Field>
          <fieldset>
            <legend className="label">{t('caregivers.scopes')}</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {SCOPES.map((scope) => (
                <label key={scope} className="flex items-center gap-2 rounded-control border border-line px-3 py-2 text-sm">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-[var(--color-primary)]"
                    checked={scopes.includes(scope)}
                    onChange={(event) =>
                      setScopes((current) => (event.target.checked ? [...current, scope] : current.filter((item) => item !== scope)))
                    }
                  />
                  {t(`scope.${scope}`)}
                </label>
              ))}
            </div>
          </fieldset>
          <Field label={t('caregivers.note')} optional>
            {(props) => <TextInput {...props} value={note} onChange={(event) => setNote(event.target.value)} />}
          </Field>
        </div>
      </Modal>

      <Modal open={logOpen} onClose={() => setLogOpen(false)} title={t('caregivers.accessLog')} description={t('caregivers.accessLogBody')} size="lg">
        {accessLog.loading ? (
          <LoadingState />
        ) : !accessLog.data?.items.length ? (
          <EmptyState icon={<Eye className="h-8 w-8" />} title={t('caregivers.noLog')} />
        ) : (
          <ul className="divide-y divide-line">
            {accessLog.data.items.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                <span className="text-ink">
                  {entry.actor?.full_name ?? t('common.unknown')}{' '}
                  <span className="text-caption text-ink-soft">({entry.actor ? t(`role.${entry.actor.role}`) : ''})</span>
                </span>
                <span className="text-caption text-ink-soft">
                  {entry.resource ?? entry.action} · {entry.created_at.slice(0, 16).replace('T', ' ')}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Modal>
    </div>
  )
}

