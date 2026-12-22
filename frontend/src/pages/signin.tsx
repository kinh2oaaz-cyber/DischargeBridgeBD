import { useState, type FormEvent } from 'react'
import { Eye, EyeOff, LogIn } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Field, TextInput } from '../components/ui/form'
import { InlineNotice } from '../components/ui/feedback'
import { useAuth } from '../contexts/AuthContext'
import { useT } from '../i18n'
import { AuthLayout } from '../layouts/AuthLayout'
import { errorText, fieldErrors } from '../services/errors'

export default function SignIn() {
  const t = useT()
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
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
      await signIn(email.trim(), password)
      const from = (location.state as { from?: string } | null)?.from
      navigate(from && from.startsWith('/') ? from : '/app', { replace: true })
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
        <h1 className="font-display text-3xl font-semibold text-ink">{t('auth.signin.title')}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t('auth.signin.subtitle')}</p>

        <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
          {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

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

          <Field label={t('auth.password')} error={fields.password}>
            {(props) => (
              <div className="relative">
                <TextInput
                  {...props}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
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
            {busy ? t('auth.signingIn') : t('auth.signin')}
            {!busy ? <LogIn className="h-4 w-4" aria-hidden="true" /> : null}
          </button>
        </form>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm">
          <Link to="/forgot-password" className="link">
            {t('auth.forgot')}
          </Link>
          <p className="text-ink-soft">
            {t('auth.noAccount')}{' '}
            <Link to="/signup" className="link">
              {t('auth.signup')}
            </Link>
          </p>
        </div>
      </div>
    </AuthLayout>
  )
}
