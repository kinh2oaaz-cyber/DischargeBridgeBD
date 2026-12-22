import { useEffect, useState, type FormEvent } from 'react'
import { KeyRound, LogOut, Save, UserRound } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Field, TextInput } from '../components/ui/form'
import { InlineNotice, LoadingState } from '../components/ui/feedback'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { useToast } from '../components/ui/toast'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api, setAccessToken } from '../services/api'
import { errorText, fieldErrors } from '../services/errors'
import type { PatientProfile, ProfessionalProfile, TokenResponse, User } from '../types/api'

interface ProfileResponse {
  user: User
  patient_profile: PatientProfile | null
  professional_profile: ProfessionalProfile | null
}

const BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']

export default function Profile() {
  const t = useT()
  const toast = useToast()
  const navigate = useNavigate()
  const { user, signOut } = useAuth()
  usePageTitle(`${t('nav.profile')} - DischargeBridge BD`)

  const profile = useAsync(() => api.get<ProfileResponse>('/api/v1/users/me/profile'), [])
  const [form, setForm] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fields, setFields] = useState<Record<string, string>>({})

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [repeatPassword, setRepeatPassword] = useState('')
  const [passwordBusy, setPasswordBusy] = useState(false)
  const [passwordMessage, setPasswordMessage] = useState<{ tone: 'success' | 'danger'; text: string } | null>(null)

  useEffect(() => {
    const data = profile.data
    if (!data) return
    if (data.patient_profile) {
      const p = data.patient_profile
      setForm({
        date_of_birth: p.date_of_birth ?? '',
        sex: p.sex ?? '',
        blood_group: p.blood_group ?? '',
        address: p.address ?? '',
        district: p.district ?? '',
        emergency_contact_name: p.emergency_contact_name ?? '',
        emergency_contact_phone: p.emergency_contact_phone ?? '',
        primary_language: p.primary_language,
      })
    } else if (data.professional_profile) {
      setForm({
        designation: data.professional_profile.designation ?? '',
        department: data.professional_profile.department ?? '',
      })
    }
  }, [profile.data])

  const set = (key: string) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }))

  const saveProfile = async (event: FormEvent) => {
    event.preventDefault()
    setSaving(true)
    setError(null)
    setFields({})
    try {
      const payload = Object.fromEntries(
        Object.entries(form).filter(([, value]) => value !== ''),
      )
      await api.put<ProfileResponse>('/api/v1/users/me/profile', payload)
      toast.success(t('profile.saved'))
      profile.reload()
    } catch (err) {
      setError(errorText(err))
      setFields(fieldErrors(err))
    } finally {
      setSaving(false)
    }
  }

  const changePassword = async (event: FormEvent) => {
    event.preventDefault()
    if (newPassword !== repeatPassword) {
      setPasswordMessage({ tone: 'danger', text: t('profile.passwordMismatch') })
      return
    }
    setPasswordBusy(true)
    setPasswordMessage(null)
    try {
      const result = await api.post<TokenResponse>('/api/v1/auth/password/change', {
        current_password: currentPassword,
        new_password: newPassword,
      })
      setAccessToken(result.access_token)
      setCurrentPassword('')
      setNewPassword('')
      setRepeatPassword('')
      setPasswordMessage({ tone: 'success', text: t('profile.passwordChanged') })
    } catch (err) {
      setPasswordMessage({ tone: 'danger', text: errorText(err) })
    } finally {
      setPasswordBusy(false)
    }
  }

  if (!user) return null
  const isPatient = user.role === 'patient'
  const isProfessional = user.role === 'professional'
  const canEdit = isPatient || isProfessional

  return (
    <div className="space-y-6">
      <PageHeader title={t('nav.profile')} subtitle={t('profile.subtitle')} />

      <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
        <SectionCard title={t('profile.account')}>
          <dl className="space-y-3 text-sm">
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-soft">{t('auth.fullName')}</dt>
              <dd className="font-medium text-ink">{user.full_name}</dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-soft">{t('auth.email')}</dt>
              <dd className="truncate font-medium text-ink">{user.email}</dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-soft">{t('auth.role')}</dt>
              <dd className="font-medium text-ink">{t(`role.${user.role}`)}</dd>
            </div>
            {user.phone ? (
              <div className="flex items-center justify-between gap-3">
                <dt className="text-ink-soft">{t('auth.phone')}</dt>
                <dd className="font-medium text-ink">{user.phone}</dd>
              </div>
            ) : null}
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-soft">{t('common.language')}</dt>
              <dd>
                <LanguageSwitcher />
              </dd>
            </div>
          </dl>
          <button
            type="button"
            className="btn btn-secondary mt-4"
            onClick={async () => {
              await signOut()
              navigate('/')
            }}
          >
            <LogOut className="h-4 w-4" aria-hidden="true" /> {t('nav.signout')}
          </button>
        </SectionCard>

        <SectionCard title={t('profile.changePassword')} description={t('profile.changePasswordBody')}>
          <form onSubmit={changePassword} className="space-y-4">
            {passwordMessage ? (
              <InlineNotice tone={passwordMessage.tone}>{passwordMessage.text}</InlineNotice>
            ) : null}
            <Field label={t('profile.currentPassword')}>
              {(props) => (
                <TextInput
                  {...props}
                  type="password"
                  autoComplete="current-password"
                  required
                  value={currentPassword}
                  onChange={(event) => setCurrentPassword(event.target.value)}
                />
              )}
            </Field>
            <Field label={t('profile.newPassword')} hint={t('auth.passwordHint')}>
              {(props) => (
                <TextInput
                  {...props}
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                />
              )}
            </Field>
            <Field label={t('profile.repeatPassword')}>
              {(props) => (
                <TextInput
                  {...props}
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={repeatPassword}
                  onChange={(event) => setRepeatPassword(event.target.value)}
                />
              )}
            </Field>
            <button type="submit" className="btn btn-primary" disabled={passwordBusy}>
              <KeyRound className="h-4 w-4" aria-hidden="true" />
              {passwordBusy ? t('common.saving') : t('profile.updatePassword')}
            </button>
          </form>
        </SectionCard>
      </div>

      {canEdit ? (
        <SectionCard
          title={isPatient ? t('profile.patientDetails') : t('profile.professionalDetails')}
          description={t('profile.detailsBody')}
        >
          {profile.loading ? (
            <LoadingState />
          ) : (
            <form onSubmit={saveProfile} className="space-y-4">
              {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}
              {isPatient ? (
                <>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label={t('profile.dob')} error={fields.date_of_birth}>
                      {(props) => (
                        <TextInput {...props} type="date" max={new Date().toISOString().slice(0, 10)} value={form.date_of_birth ?? ''} onChange={set('date_of_birth')} />
                      )}
                    </Field>
                    <Field label={t('profile.sex')} error={fields.sex}>
                      {(props) => (
                        <select {...props} className="input" value={form.sex ?? ''} onChange={(event) => setForm({ ...form, sex: event.target.value })}>
                          <option value="">{t('common.none')}</option>
                          <option value="male">Male</option>
                          <option value="female">Female</option>
                          <option value="other">Other</option>
                        </select>
                      )}
                    </Field>
                    <Field label={t('profile.bloodGroup')} error={fields.blood_group}>
                      {(props) => (
                        <select {...props} className="input" value={form.blood_group ?? ''} onChange={(event) => setForm({ ...form, blood_group: event.target.value })}>
                          <option value="">{t('common.none')}</option>
                          {BLOOD_GROUPS.map((group) => (
                            <option key={group} value={group}>
                              {group}
                            </option>
                          ))}
                        </select>
                      )}
                    </Field>
                    <Field label={t('profile.district')} error={fields.district}>
                      {(props) => <TextInput {...props} value={form.district ?? ''} onChange={set('district')} />}
                    </Field>
                  </div>
                  <Field label={t('profile.address')} error={fields.address}>
                    {(props) => <TextInput {...props} value={form.address ?? ''} onChange={set('address')} />}
                  </Field>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label={t('profile.emergencyName')}>
                      {(props) => <TextInput {...props} value={form.emergency_contact_name ?? ''} onChange={set('emergency_contact_name')} />}
                    </Field>
                    <Field label={t('profile.emergencyPhone')}>
                      {(props) => <TextInput {...props} type="tel" value={form.emergency_contact_phone ?? ''} onChange={set('emergency_contact_phone')} />}
                    </Field>
                  </div>
                </>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label={t('profile.designation')}>
                    {(props) => <TextInput {...props} value={form.designation ?? ''} onChange={set('designation')} />}
                  </Field>
                  <Field label={t('profile.department')}>
                    {(props) => <TextInput {...props} value={form.department ?? ''} onChange={set('department')} />}
                  </Field>
                </div>
              )}
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <Save className="h-4 w-4" aria-hidden="true" /> {saving ? t('common.saving') : t('common.save')}
              </button>
            </form>
          )}
        </SectionCard>
      ) : (
        <SectionCard title={t('profile.noProfileTitle')}>
          <p className="flex items-center gap-2 text-sm text-ink-soft">
            <UserRound className="h-4 w-4" aria-hidden="true" /> {t('profile.noProfileBody')}
          </p>
        </SectionCard>
      )}
    </div>
  )
}
