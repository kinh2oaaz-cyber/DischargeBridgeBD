import { useState, type FormEvent } from 'react'
import { ArrowLeft, MailCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Field, TextInput } from '../components/ui/form'
import { InlineNotice } from '../components/ui/feedback'
import { useT } from '../i18n'
import { AuthLayout } from '../layouts/AuthLayout'
import { api } from '../services/api'
import { errorText } from '../services/errors'

interface ForgotResponse {
  detail: string
  email_delivery: 'sent' | 'unconfigured'
}

export default function ForgotPassword() {
  const t = useT()
  const [email, setEmail] = useState('')
  const [result, setResult] = useState<ForgotResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const response = await api.post<ForgotResponse>('/api/v1/auth/password/forgot', {
        email: email.trim(),
      })
      setResult(response)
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
        <p className="mt-1 text-sm text-ink-soft">
          Enter your email and we will start a password reset if an account exists.
        </p>

        {result ? (
          <div className="mt-6 space-y-4">
            <div className="flex items-start gap-3 rounded-control bg-success-soft p-4 text-success">
              <MailCheck className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <p className="text-sm">{result.detail}</p>
            </div>
            {result.email_delivery === 'unconfigured' ? (
              <InlineNotice tone="warning">
                Email delivery is not set up on this server, so the reset link may not arrive. Ask your
                administrator for help if you are locked out.
              </InlineNotice>
            ) : null}
          </div>
        ) : (
          <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
            {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}
            <Field label={t('auth.email')}>
              {(props) => (
                <TextInput
                  {...props}
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              )}
            </Field>
            <button type="submit" className="btn btn-primary w-full" disabled={busy}>
              {busy ? t('common.loading') : 'Send reset request'}
            </button>
          </form>
        )}

        <Link to="/signin" className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-primary">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> {t('nav.signin')}
        </Link>
      </div>
    </AuthLayout>
  )
}
