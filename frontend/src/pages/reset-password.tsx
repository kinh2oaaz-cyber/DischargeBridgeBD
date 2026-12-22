import { useState, type FormEvent } from 'react'
import { CheckCircle2 } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { Field, TextInput } from '../components/ui/form'
import { InlineNotice } from '../components/ui/feedback'
import { useT } from '../i18n'
import { AuthLayout } from '../layouts/AuthLayout'
import { api } from '../services/api'
import { errorText } from '../services/errors'

export default function ResetPassword() {
  const t = useT()
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (password !== repeat) {
      setError('The two passwords do not match.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await api.post('/api/v1/auth/password/reset', { token, new_password: password })
      setDone(true)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout>
      <div className="card card-pad sm:p-8">
        <h1 className="font-display text-3xl font-semibold text-ink">{t('auth.resetTitle')}</h1>

        {!token ? (
          <p className="mt-4 text-sm text-ink-soft">
            This link is incomplete - open the reset link from your email again, or{' '}
            <Link to="/forgot-password" className="link">
              request a new one
            </Link>
            .
          </p>
        ) : done ? (
          <div className="mt-4 space-y-4">
            <div className="flex items-start gap-3 rounded-control bg-success-soft p-4 text-success">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <p className="text-sm">Your password has been updated. You can sign in now.</p>
            </div>
            <Link to="/signin" className="btn btn-primary w-full">
              {t('nav.signin')}
            </Link>
          </div>
        ) : (
          <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
            {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}
            <Field label="New password" hint={t('auth.passwordHint')}>
              {(props) => (
                <TextInput
                  {...props}
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              )}
            </Field>
            <Field label="Repeat new password">
              {(props) => (
                <TextInput
                  {...props}
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={repeat}
                  onChange={(event) => setRepeat(event.target.value)}
                />
              )}
            </Field>
            <button type="submit" className="btn btn-primary w-full" disabled={busy}>
              {busy ? t('common.saving') : 'Update password'}
            </button>
          </form>
        )}
      </div>
    </AuthLayout>
  )
}
