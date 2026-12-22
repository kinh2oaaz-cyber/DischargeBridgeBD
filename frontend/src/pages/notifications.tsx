import { useState } from 'react'
import { Bell, BellOff, CheckCheck } from 'lucide-react'
import { EmptyState, ErrorState, LoadingState } from '../components/ui/feedback'
import { Field, Select } from '../components/ui/form'
import { PageHeader, Pagination, SectionCard } from '../components/ui/layout'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../components/ui/toast'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { Notification, NotificationPreferences, Page } from '../types/api'

const PAGE_SIZE = 15

const PREFS: { key: keyof Omit<NotificationPreferences, 'channel'>; label: string }[] = [
  { key: 'medication_reminders', label: 'notif.medication' },
  { key: 'followup_reminders', label: 'notif.followup' },
  { key: 'care_task_reminders', label: 'notif.tasks' },
  { key: 'caregiver_updates', label: 'notif.caregiver' },
]

export default function Notifications() {
  const t = useT()
  const toast = useToast()
  usePageTitle(`${t('nav.notifications')} - DischargeBridge BD`)

  const [page, setPage] = useState(1)
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [prefs, setPrefs] = useState<NotificationPreferences | null>(null)
  const [savingPrefs, setSavingPrefs] = useState(false)

  const list = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (unreadOnly) params.set('unread', 'true')
    return api.get<Page<Notification>>(`/api/v1/notifications?${params.toString()}`)
  }, [page, unreadOnly])

  const preferences = useAsync(() => api.get<NotificationPreferences>('/api/v1/notifications/preferences'), [])
  const current = prefs ?? preferences.data

  const markRead = async (notification: Notification) => {
    if (notification.read_at) return
    try {
      await api.post(`/api/v1/notifications/${notification.id}/read`)
      list.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const markAll = async () => {
    try {
      await api.post('/api/v1/notifications/read-all')
      toast.success(t('notif.allRead'))
      list.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const savePrefs = async (next: NotificationPreferences) => {
    setPrefs(next)
    setSavingPrefs(true)
    try {
      const saved = await api.put<NotificationPreferences>('/api/v1/notifications/preferences', next)
      setPrefs(saved)
      toast.success(t('notif.prefsSaved'))
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setSavingPrefs(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('nav.notifications')}
        subtitle={t('notif.subtitle')}
        actions={
          <button type="button" className="btn btn-secondary" onClick={markAll}>
            <CheckCheck className="h-4 w-4" aria-hidden="true" /> {t('notif.markAll')}
          </button>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[1.3fr_0.7fr]">
        <SectionCard
          title={t('notif.inbox')}
          actions={
            <button
              type="button"
              className="btn btn-ghost min-h-9"
              aria-pressed={unreadOnly}
              onClick={() => {
                setUnreadOnly((value) => !value)
                setPage(1)
              }}
            >
              {unreadOnly ? t('notif.showAll') : t('notif.showUnread')}
            </button>
          }
        >
          {list.loading ? (
            <LoadingState />
          ) : list.error ? (
            <ErrorState title={t('common.errorTitle')} message={errorText(list.error)} onRetry={list.reload} retryLabel={t('common.retry')} />
          ) : !list.data?.items.length ? (
            <EmptyState icon={<BellOff className="h-8 w-8" />} title={t('notif.empty')} body={t('notif.emptyBody')} />
          ) : (
            <>
              <ul className="divide-y divide-line">
                {list.data.items.map((notification) => (
                  <li key={notification.id} className={`py-3 ${notification.read_at ? '' : 'bg-primary-soft/40 -mx-3 px-3'}`}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-ink">{notification.title}</p>
                        {notification.body ? <p className="mt-0.5 text-sm text-ink-soft">{notification.body}</p> : null}
                        <p className="mt-1 text-caption text-ink-faint">{notification.created_at.slice(0, 16).replace('T', ' ')}</p>
                      </div>
                      <div className="flex shrink-0 flex-col items-end gap-1">
                        <StatusBadge status={notification.delivery_status} />
                        {!notification.read_at ? (
                          <button type="button" className="btn btn-ghost min-h-8 px-2 text-caption" onClick={() => markRead(notification)}>
                            {t('notif.markRead')}
                          </button>
                        ) : null}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
              <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={setPage} />
            </>
          )}
        </SectionCard>

        <SectionCard title={t('notif.prefsTitle')} description={t('notif.prefsBody')}>
          {preferences.loading || !current ? (
            <LoadingState />
          ) : (
            <div className="space-y-4">
              {PREFS.map((pref) => (
                <label key={pref.key} className="flex items-center justify-between gap-3 text-sm text-ink">
                  <span>{t(pref.label)}</span>
                  <input
                    type="checkbox"
                    className="h-5 w-5 rounded border-line-strong accent-[var(--color-primary)]"
                    checked={current[pref.key]}
                    disabled={savingPrefs}
                    onChange={(event) => savePrefs({ ...current, [pref.key]: event.target.checked })}
                  />
                </label>
              ))}
              <Field label={t('notif.channel')}>
                {(props) => (
                  <Select
                    {...props}
                    value={current.channel}
                    disabled={savingPrefs}
                    onChange={(event) => savePrefs({ ...current, channel: event.target.value as 'in_app' | 'email' })}
                  >
                    <option value="in_app">{t('notif.inApp')}</option>
                    <option value="email">{t('notif.email')}</option>
                  </Select>
                )}
              </Field>
              <p className="rounded-control bg-surface-sunken p-3 text-caption text-ink-soft">{t('notif.emailHonesty')}</p>
            </div>
          )}
        </SectionCard>
      </div>

      <p className="flex items-center gap-2 text-caption text-ink-soft">
        <Bell className="h-4 w-4" aria-hidden="true" /> {t('notif.footer')}
      </p>
    </div>
  )
}
