import { Link, useParams } from 'react-router-dom'
import { HeartPulse, PhoneCall, ShieldAlert } from 'lucide-react'
import { ErrorState, LoadingState } from '../components/ui/feedback'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { EmergencyCardPreview } from '../types/api'

/** Public read-only view of a patient's emergency card (token in the URL). */
export default function EmergencyCardPublic() {
  const { token = '' } = useParams()
  const t = useT()
  usePageTitle(t('qr.publicTitle'))
  const card = useAsync(
    () => api.get<EmergencyCardPreview>(`/api/v1/emergency/${encodeURIComponent(token)}`),
    [token],
  )

  return (
    <div className="min-h-screen bg-canvas">
      <header className="border-b border-line bg-danger text-white">
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-4 py-3">
          <span className="flex items-center gap-2 font-semibold">
            <HeartPulse className="h-5 w-5" aria-hidden="true" /> {t('qr.publicHeader')}
          </span>
          <a href="tel:999" className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1.5 text-sm font-bold">
            <PhoneCall className="h-4 w-4" aria-hidden="true" /> 999
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-2xl px-4 py-6">
        {card.loading ? (
          <LoadingState />
        ) : card.error || !card.data ? (
          <ErrorState
            title={t('qr.publicUnavailable')}
            message={
              card.error && errorText(card.error) !== t('qr.publicUnavailable')
                ? errorText(card.error)
                : null
            }
          />
        ) : (
          <article className="card card-pad space-y-5">
            <div>
              <h1 className="font-display text-2xl font-semibold text-ink">
                {card.data.name ?? t('qr.publicAnonymous')}
              </h1>
              {card.data.blood_group ? (
                <p className="mt-1 text-sm text-ink-soft">
                  {t('qr.field.blood_group')}: <span className="font-semibold text-danger">{card.data.blood_group}</span>
                </p>
              ) : null}
            </div>

            {card.data.emergency_contact ? (
              <div className="rounded-control bg-danger-soft p-4">
                <p className="text-caption font-semibold uppercase tracking-wide text-danger">
                  {t('qr.emergencyContact')}
                </p>
                <p className="mt-1 font-medium text-ink">{card.data.emergency_contact.name}</p>
                {card.data.emergency_contact.phone ? (
                  <a href={`tel:${card.data.emergency_contact.phone}`} className="mt-1 inline-flex items-center gap-2 font-semibold text-danger underline underline-offset-2">
                    <PhoneCall className="h-4 w-4" aria-hidden="true" /> {card.data.emergency_contact.phone}
                  </a>
                ) : null}
              </div>
            ) : null}

            {card.data.medications.length ? (
              <section>
                <h2 className="text-sm font-semibold text-ink">{t('qr.currentMedicines')}</h2>
                <ul className="mt-1.5 space-y-1 text-sm text-ink-soft">
                  {card.data.medications.map((med, index) => (
                    <li key={index}>
                      <span className="font-medium text-ink">{med.name}</span>{' '}
                      {[med.dosage, med.frequency, med.times.join(', ')].filter(Boolean).join(' · ')}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            {card.data.discharge ? (
              <section>
                <h2 className="text-sm font-semibold text-ink">{t('qr.dischargeInfo')}</h2>
                <p className="mt-1 text-sm text-ink-soft">
                  {[card.data.discharge.hospital_name, card.data.discharge.discharged_on, card.data.discharge.title]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              </section>
            ) : null}

            {card.data.instructions ? (
              <section>
                <h2 className="text-sm font-semibold text-ink">{t('qr.instructions')}</h2>
                <p className="mt-1 whitespace-pre-line text-sm text-ink-soft">{card.data.instructions}</p>
              </section>
            ) : null}

            <p className="flex items-start gap-2 rounded-control bg-warning-soft p-3 text-caption text-warning">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              {card.data.disclaimer}
            </p>
          </article>
        )}

        <p className="mt-6 text-center text-caption text-ink-faint">
          {t('qr.publicFooter')}{' '}
          <Link to="/" className="link">
            DischargeBridge BD
          </Link>
        </p>
      </main>
    </div>
  )
}
