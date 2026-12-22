import { useState, type FormEvent } from 'react'
import { Eye, EyeOff, UserPlus } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { Field, Select, TextInput } from '../components/ui/form'
import { InlineNotice } from '../components/ui/feedback'
import { useAuth } from '../contexts/AuthContext'
import { useLocale, useT } from '../i18n'
import { AuthLayout } from '../layouts/AuthLayout'
import { errorText, fieldErrors } from '../services/errors'

export default function SignUp() {
  const t = useT()
  const { locale } = useLocale()
  const { signUp } = useAuth()
  const navigate = useNavigate()

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<'patient' | 'caregiver'>('patient')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fields, setFields] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setFields({})
    try {
      await signUp({
        email: email.trim(),
        password,
        full_name: fullName.trim(),
        role,
        locale,
        phone: phone.trim() || undefined,
      })
      navigate('/app', { replace: true })
    } catch (err) {
      setError(errorText(err))
      setFields(fieldErrors(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout>
      <div className="card card-pad sm:p-8">
        <h1 className="font-display text-3xl font-semibold text-ink">{t('auth.signup.title')}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t('auth.signup.subtitle')}</p>

        <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
          {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

          <Field label={t('auth.fullName')} error={fields.full_name}>
            {(props) => (
              <TextInput
                {...props}
                autoComplete="name"
                required
                minLength={2}
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
              />
            )}
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('auth.email')} error={fields.email}>
              {(props) => (
                <TextInput
                  {...props}
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@example.com"
                />
              )}
            </Field>
            <Field label={t('auth.phone')} optional error={fields.phone}>
              {(props) => (
                <TextInput
                  {...props}
                  type="tel"
                  autoComplete="tel"
                  value={phone}
                  onChange={(event) => setPhone(event.target.value)}
                  placeholder="+8801XXXXXXXXX"
                />
              )}
            </Field>
          </div>

          <Field label={t('auth.role')}>
            {(props) => (
              <Select
                {...props}
                value={role}
                onChange={(event) => setRole(event.target.value as 'patient' | 'caregiver')}
              >
                <option value="patient">{t('role.patient')}</option>
                <option value="caregiver">{t('role.caregiver')}</option>
              </Select>
            )}
          </Field>

          <Field label={t('auth.password')} hint={t('auth.passwordHint')} error={fields.password}>
            {(props) => (
              <div className="relative">
                <TextInput
                  {...props}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className="pr-12"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  className="absolute inset-y-0 right-0 grid w-11 place-items-center text-ink-faint hover:text-ink"
                  aria-label={showPassword ? t('auth.hidePassword') : t('auth.showPassword')}
                  aria-pressed={showPassword}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            )}
          </Field>

          <button type="submit" className="btn btn-primary w-full" disabled={busy}>
            {busy ? t('auth.creating') : t('auth.signup')}
            {!busy ? <UserPlus className="h-4 w-4" aria-hidden="true" /> : null}
          </button>
        </form>

        <p className="mt-4 text-sm text-ink-soft">
          {t('auth.haveAccount')}{' '}
          <Link to="/signin" className="link">
            {t('auth.signin')}
          </Link>
        </p>
      </div>
    </AuthLayout>
  )
}
