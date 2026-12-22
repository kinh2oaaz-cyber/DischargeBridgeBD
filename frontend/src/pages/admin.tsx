import { useState } from 'react'
import {
  Building2,
  FileSearch,
  ScrollText,
  Settings2,
  ShieldCheck,
  Users,
} from 'lucide-react'
import { EmptyState, ErrorState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { Field, Select, TextInput } from '../components/ui/form'
import { PageHeader, Pagination, SectionCard } from '../components/ui/layout'
import { ConfirmDialog, Modal } from '../components/ui/overlay'
import { useToast } from '../components/ui/toast'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { AuditLog, Hospital, Page, SystemSetting, User } from '../types/api'

type Tab = 'users' | 'hospitals' | 'queue' | 'audit' | 'settings'

interface QueueItem {
  kind: 'extraction' | 'guide'
  id: string
  title: string
  status: string
  record_id: string | null
  patient_name: string | null
  discharged_on: string | null
  hospital_name: string | null
  created_at: string
}

const ROLES = ['patient', 'caregiver', 'professional', 'hospital_admin', 'system_admin'] as const
const HOSPITAL_TYPES = ['government', 'private', 'ngou', 'military', 'other'] as const
const PAGE_SIZE = 10

export default function Admin() {
  const t = useT()
  const { user } = useAuth()
  usePageTitle(`${t('nav.admin')} - DischargeBridge BD`)
  const [tab, setTab] = useState<Tab>('users')

  if (!user) return null
  if (user.role !== 'system_admin') {
    return (
      <div>
        <PageHeader title={t('nav.admin')} />
        <EmptyState icon={<ShieldCheck className="h-8 w-8" />} title={t('admin.noAccess')} body={t('admin.noAccessBody')} />
      </div>
    )
  }

  const tabs: { id: Tab; label: string; icon: typeof Users }[] = [
    { id: 'users', label: t('admin.users'), icon: Users },
    { id: 'hospitals', label: t('admin.hospitals'), icon: Building2 },
    { id: 'queue', label: t('admin.queue'), icon: FileSearch },
    { id: 'audit', label: t('admin.audit'), icon: ScrollText },
    { id: 'settings', label: t('admin.settings'), icon: Settings2 },
  ]

  return (
    <div className="space-y-6">
      <PageHeader title={t('nav.admin')} subtitle={t('admin.subtitle')} />

      <div className="flex flex-wrap gap-1 rounded-control border border-line bg-surface p-1" role="tablist" aria-label={t('nav.admin')}>
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            onClick={() => setTab(item.id)}
            className={`inline-flex min-h-9 items-center gap-2 rounded-[0.45rem] px-3 text-sm font-medium transition-colors ${
              tab === item.id ? 'bg-primary text-white' : 'text-ink-soft hover:bg-surface-sunken hover:text-ink'
            }`}
          >
            <item.icon className="h-4 w-4" aria-hidden="true" />
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'users' ? <UsersTab currentUserId={user.id} /> : null}
      {tab === 'hospitals' ? <HospitalsTab /> : null}
      {tab === 'queue' ? <QueueTab /> : null}
      {tab === 'audit' ? <AuditTab /> : null}
      {tab === 'settings' ? <SettingsTab /> : null}
    </div>
  )
}

function UsersTab({ currentUserId }: { currentUserId: string }) {
  const t = useT()
  const toast = useToast()
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [role, setRole] = useState('')
  const [page, setPage] = useState(1)

  const users = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (query) params.set('search', query)
    if (role) params.set('role', role)
    return api.get<Page<User>>(`/api/v1/admin/users?${params.toString()}`)
  }, [query, role, page])

  const patch = async (target: User, body: Record<string, unknown>) => {
    try {
      await api.patch(`/api/v1/admin/users/${target.id}`, body)
      toast.success(t('admin.userUpdated'))
      users.reload()
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  return (
    <SectionCard
      title={t('admin.users')}
      actions={
        <div className="flex flex-wrap gap-2">
          <Select aria-label={t('auth.role')} value={role} onChange={(event) => { setRole(event.target.value); setPage(1) }} className="min-h-10 w-auto">
            <option value="">{t('common.all')}</option>
            {ROLES.map((value) => (
              <option key={value} value={value}>{t(`role.${value}`)}</option>
            ))}
          </Select>
          <form
            onSubmit={(event) => {
              event.preventDefault()
              setQuery(search.trim())
              setPage(1)
            }}
            className="flex gap-2"
          >
            <TextInput aria-label={t('common.search')} placeholder={t('admin.searchUsers')} value={search} onChange={(event) => setSearch(event.target.value)} className="min-h-10" />
            <button type="submit" className="btn btn-secondary min-h-10">{t('common.search')}</button>
          </form>
        </div>
      }
    >
      {users.loading ? (
        <LoadingState />
      ) : users.error ? (
        <ErrorState title={t('common.errorTitle')} message={errorText(users.error)} onRetry={users.reload} retryLabel={t('common.retry')} />
      ) : !users.data?.items.length ? (
        <EmptyState title={t('admin.noUsers')} />
      ) : (
        <>
          <ul className="divide-y divide-line">
            {users.data.items.map((target) => (
              <li key={target.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{target.full_name}</p>
                  <p className="truncate text-caption text-ink-soft">{target.email}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Select
                    aria-label={t('auth.role')}
                    value={target.role}
                    onChange={(event) => patch(target, { role: event.target.value })}
                    className="min-h-9 w-auto text-xs"
                    disabled={target.id === currentUserId}
                  >
                    {ROLES.map((value) => (
                      <option key={value} value={value}>{t(`role.${value}`)}</option>
                    ))}
                  </Select>
                  <span className={`badge ${target.is_active ? 'badge-success' : 'badge-danger'}`}>
                    {target.is_active ? t('admin.active') : t('admin.inactive')}
                  </span>
                  <button
                    type="button"
                    className="btn btn-secondary min-h-9 px-3 text-xs"
                    disabled={target.id === currentUserId}
                    onClick={() => patch(target, { is_active: !target.is_active })}
                  >
                    {target.is_active ? t('admin.deactivate') : t('admin.activate')}
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} total={users.data.total} onPage={setPage} />
        </>
      )}
    </SectionCard>
  )
}

function HospitalsTab() {
  const t = useT()
  const toast = useToast()
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<Hospital | null>(null)
  const [deleting, setDeleting] = useState<Hospital | null>(null)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ name: '', district: '', address: '', phone: '', hospital_type: 'private' })

  const hospitals = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (query) params.set('search', query)
    return api.get<Page<Hospital>>(`/api/v1/admin/hospitals?${params.toString()}`)
  }, [query, page])

  const openCreate = () => {
    setEditing(null)
    setForm({ name: '', district: '', address: '', phone: '', hospital_type: 'private' })
    setOpen(true)
  }

  const openEdit = (hospital: Hospital) => {
    setEditing(hospital)
    setForm({
      name: hospital.name,
      district: hospital.district ?? '',
      address: hospital.address ?? '',
      phone: hospital.phone ?? '',
      hospital_type: hospital.hospital_type ?? 'private',
    })
    setOpen(true)
  }

  const save = async () => {
    setBusy(true)
    try {
      const body = {
        name: form.name.trim(),
        district: form.district.trim() || null,
        address: form.address.trim() || null,
        phone: form.phone.trim() || null,
        hospital_type: form.hospital_type,
      }
      if (editing) await api.patch(`/api/v1/admin/hospitals/${editing.id}`, body)
      else await api.post('/api/v1/admin/hospitals', body)
      toast.success(t('admin.hospitalSaved'))
      setOpen(false)
      hospitals.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!deleting) return
    setBusy(true)
    try {
      await api.delete(`/api/v1/admin/hospitals/${deleting.id}`)
      toast.success(t('admin.hospitalDeleted'))
      setDeleting(null)
      hospitals.reload()
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <SectionCard
      title={t('admin.hospitals')}
      actions={
        <div className="flex gap-2">
          <form
            onSubmit={(event) => {
              event.preventDefault()
              setQuery(search.trim())
              setPage(1)
            }}
            className="flex gap-2"
          >
            <TextInput aria-label={t('common.search')} placeholder={t('admin.searchHospitals')} value={search} onChange={(event) => setSearch(event.target.value)} className="min-h-10" />
            <button type="submit" className="btn btn-secondary min-h-10">{t('common.search')}</button>
          </form>
          <button type="button" className="btn btn-primary min-h-10" onClick={openCreate}>{t('admin.addHospital')}</button>
        </div>
      }
    >
      {hospitals.loading ? (
        <LoadingState />
      ) : !hospitals.data?.items.length ? (
        <EmptyState icon={<Building2 className="h-8 w-8" />} title={t('admin.noHospitals')} />
      ) : (
        <>
          <ul className="divide-y divide-line">
            {hospitals.data.items.map((hospital) => (
              <li key={hospital.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="text-sm font-medium text-ink">{hospital.name}</p>
                  <p className="text-caption text-ink-soft">
                    {[hospital.district, hospital.hospital_type, hospital.phone].filter(Boolean).join(' · ')}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button type="button" className="btn btn-secondary min-h-9 px-3" onClick={() => openEdit(hospital)}>{t('common.edit')}</button>
                  <button type="button" className="btn btn-danger-quiet min-h-9 px-3" onClick={() => setDeleting(hospital)}>{t('common.delete')}</button>
                </div>
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} total={hospitals.data.total} onPage={setPage} />
        </>
      )}

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={editing ? t('admin.editHospital') : t('admin.addHospital')}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setOpen(false)} disabled={busy}>{t('common.cancel')}</button>
            <button type="button" className="btn btn-primary" onClick={save} disabled={busy || !form.name.trim()}>{busy ? t('common.saving') : t('common.save')}</button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label={t('records.hospital')}>
            {(props) => <TextInput {...props} required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />}
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('profile.district')} optional>
              {(props) => <TextInput {...props} value={form.district} onChange={(event) => setForm({ ...form, district: event.target.value })} />}
            </Field>
            <Field label={t('auth.phone')} optional>
              {(props) => <TextInput {...props} value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} />}
            </Field>
          </div>
          <Field label={t('admin.hospitalType')}>
            {(props) => (
              <Select {...props} value={form.hospital_type} onChange={(event) => setForm({ ...form, hospital_type: event.target.value })}>
                {HOSPITAL_TYPES.map((value) => (
                  <option key={value} value={value}>{t(`hospitalType.${value}`)}</option>
                ))}
              </Select>
            )}
          </Field>
          <Field label={t('profile.address')} optional>
            {(props) => <TextInput {...props} value={form.address} onChange={(event) => setForm({ ...form, address: event.target.value })} />}
          </Field>
        </div>
      </Modal>

      <ConfirmDialog
        open={deleting !== null}
        title={t('admin.deleteHospital')}
        body={deleting?.name}
        confirmLabel={t('common.delete')}
        tone="danger"
        busy={busy}
        onConfirm={remove}
        onClose={() => setDeleting(null)}
      />
    </SectionCard>
  )
}

function QueueTab() {
  const t = useT()
  const queue = useAsync(() => api.get<QueueItem[]>('/api/v1/admin/clinical-reviews'), [])
  return (
    <SectionCard title={t('admin.queue')} description={t('admin.queueBody')}>
      {queue.loading ? (
        <LoadingState />
      ) : queue.error ? (
        <ErrorState title={t('common.errorTitle')} message={errorText(queue.error)} onRetry={queue.reload} retryLabel={t('common.retry')} />
      ) : !queue.data?.length ? (
        <EmptyState icon={<FileSearch className="h-8 w-8" />} title={t('admin.queueEmpty')} />
      ) : (
        <ul className="divide-y divide-line">
          {queue.data.map((item) => (
            <li key={`${item.kind}-${item.id}`} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-ink">{item.title}</p>
                <p className="text-caption text-ink-soft">
                  {item.kind === 'extraction'
                    ? [item.patient_name, item.hospital_name, item.discharged_on].filter(Boolean).join(' · ')
                    : t('nav.guides')}
                </p>
              </div>
              <span className="badge badge-neutral">{item.kind === 'extraction' ? t('admin.extraction') : t('admin.guide')}</span>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  )
}

function AuditTab() {
  const t = useT()
  const [action, setAction] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const logs = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (query) params.set('action', query)
    return api.get<Page<AuditLog>>(`/api/v1/admin/audit-logs?${params.toString()}`)
  }, [query, page])

  return (
    <SectionCard
      title={t('admin.audit')}
      actions={
        <form
          onSubmit={(event) => {
            event.preventDefault()
            setQuery(action.trim())
            setPage(1)
          }}
          className="flex gap-2"
        >
          <TextInput aria-label={t('admin.auditFilter')} placeholder="task.create" value={action} onChange={(event) => setAction(event.target.value)} className="min-h-10" />
          <button type="submit" className="btn btn-secondary min-h-10">{t('common.search')}</button>
        </form>
      }
    >
      {logs.loading ? (
        <LoadingState />
      ) : !logs.data?.items.length ? (
        <EmptyState icon={<ScrollText className="h-8 w-8" />} title={t('admin.noAudit')} />
      ) : (
        <>
          <ul className="divide-y divide-line">
            {logs.data.items.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                <span className="font-mono text-xs text-ink">{entry.action}</span>
                <span className="text-caption text-ink-soft">
                  {entry.actor?.email ?? t('common.unknown')} · {entry.entity_type ?? '-'} · {entry.created_at.slice(0, 16).replace('T', ' ')}
                </span>
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} total={logs.data.total} onPage={setPage} />
        </>
      )}
    </SectionCard>
  )
}

function SettingsTab() {
  const t = useT()
  const toast = useToast()
  const settings = useAsync(() => api.get<SystemSetting[]>('/api/v1/admin/settings'), [])
  const [key, setKey] = useState('')
  const [value, setValue] = useState('{}')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const save = async () => {
    setError(null)
    let parsed: unknown
    try {
      parsed = JSON.parse(value)
    } catch {
      setError(t('admin.invalidJson'))
      return
    }
    setBusy(true)
    try {
      await api.put(`/api/v1/admin/settings/${encodeURIComponent(key.trim())}`, {
        value: parsed,
        description: description.trim() || null,
      })
      toast.success(t('admin.settingSaved'))
      setKey('')
      setValue('{}')
      setDescription('')
      settings.reload()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
      <SectionCard title={t('admin.settings')}>
        {settings.loading ? (
          <LoadingState />
        ) : !settings.data?.length ? (
          <EmptyState icon={<Settings2 className="h-8 w-8" />} title={t('admin.noSettings')} />
        ) : (
          <ul className="divide-y divide-line">
            {settings.data.map((setting) => (
              <li key={setting.key} className="py-2.5">
                <p className="font-mono text-xs text-ink">{setting.key}</p>
                <p className="mt-0.5 break-all text-caption text-ink-soft">{JSON.stringify(setting.value)}</p>
                {setting.description ? <p className="text-caption text-ink-faint">{setting.description}</p> : null}
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      <SectionCard title={t('admin.setSetting')} description={t('admin.setSettingBody')}>
        <div className="space-y-4">
          {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}
          <Field label={t('admin.settingKey')} hint="ai-interpretation-enabled">
            {(props) => <TextInput {...props} value={key} onChange={(event) => setKey(event.target.value)} />}
          </Field>
          <Field label={t('admin.settingValue')} hint='{"enabled": true}'>
            {(props) => (
              <textarea {...props} rows={4} className="input font-mono text-xs" value={value} onChange={(event) => setValue(event.target.value)} />
            )}
          </Field>
          <Field label={t('admin.settingDescription')} optional>
            {(props) => <TextInput {...props} value={description} onChange={(event) => setDescription(event.target.value)} />}
          </Field>
          <button type="button" className="btn btn-primary" onClick={save} disabled={busy || !key.trim()}>
            {busy ? t('common.saving') : t('common.save')}
          </button>
        </div>
      </SectionCard>
    </div>
  )
}

