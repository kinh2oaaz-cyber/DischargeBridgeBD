import { Hospital, PhoneCall, ShieldAlert, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ErrorState, LoadingState } from '../components/ui/feedback'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useLocalized, useT } from '../i18n'
import { api } from '../services/api'
import type { EmergencyGuidance } from '../types/api'

const SIGNS = ['emergency.sign1', 'emergency.sign2', 'emergency.sign3', 'emergency.sign4', 'emergency.sign5', 'emergency.sign6']

export default function Emergency() {
  const t = useT()
  const localized = useLocalized()
  usePageTitle('Emergency help - DischargeBridge BD')
  const guidance = useAsync(() => api.get<EmergencyGuidance>('/api/v1/emergency-guidance'), [])

  return (
    <div className="page-container max-w-3xl py-10 sm:py-14">
      <header className="space-y-2">
        <p className="eyebrow text-danger">{t('emergency.eyebrow')}</p>
        <h1 className="page-title">{t('emergency.title')}</h1>
        <p className="body-text">{t('emergency.subtitle')}</p>
      </header>

      <a
        href="tel:999"
        className="mt-8 flex items-center justify-between gap-4 rounded-card bg-danger px-5 py-5 text-white shadow-pop"
      >
        <span className="flex items-center gap-4">
          <span className="grid h-12 w-12 place-items-center rounded-full bg-white/15">
            <PhoneCall className="h-6 w-6" aria-hidden="true" />
          </span>
          <span>
            <span className="block text-lg font-bold">{t('emergency.call')}</span>
            <span className="block text-sm text-white/85">{t('emergency.callHint')}</span>
          </span>
        </span>
        <span className="font-display text-4xl font-bold tabular">999</span>
      </a>

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <div className="card card-pad">
          <h2 className="flex items-center gap-2 text-body font-semibold text-ink">
            <TriangleAlert className="h-5 w-5 text-danger" aria-hidden="true" /> {t('emergency.signsTitle')}
          </h2>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-ink-soft">
            {SIGNS.map((sign) => (
              <li key={sign}>{t(sign)}</li>
            ))}
          </ul>
        </div>
        <div className="card card-pad">
          <h2 className="flex items-center gap-2 text-body font-semibold text-ink">
            <Hospital className="h-5 w-5 text-primary" aria-hidden="true" /> {t('emergency.stepsTitle')}
          </h2>
          <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-sm text-ink-soft">
            <li>{t('emergency.step1')}</li>
            <li>{t('emergency.step2')}</li>
            <li>{t('emergency.step3')}</li>
            <li>{t('emergency.step4')}</li>
          </ol>
        </div>
      </div>

      <section className="mt-6" aria-label={t('emergency.guidanceTitle')}>
        {guidance.loading ? (
          <LoadingState />
        ) : guidance.error || !guidance.data ? (
          <ErrorState title={t('common.errorTitle')} message={t('common.errorBody')} onRetry={guidance.reload} retryLabel={t('common.retry')} />
        ) : (
          <div className="rounded-card border border-danger/20 bg-danger-soft p-5 text-danger">
            <h2 className="flex items-center gap-2 text-body font-semibold">
              <ShieldAlert className="h-5 w-5" aria-hidden="true" />
              {localized(guidance.data.title_en, guidance.data.title_bn)}
            </h2>
            <p className="mt-2 text-sm leading-relaxed">
              {localized(guidance.data.body_en, guidance.data.body_bn)}
            </p>
            <p className="mt-3 text-caption opacity-80">{guidance.data.source_reference}</p>
          </div>
        )}
      </section>

      <p className="mt-8 text-caption text-ink-soft">
        {t('emergency.footer')}{' '}
        <Link to="/guides" className="link">
          {t('nav.guides')}
        </Link>
      </p>
    </div>
  )
}
