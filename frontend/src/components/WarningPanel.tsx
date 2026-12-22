import { PhoneCall, ShieldAlert } from 'lucide-react'
import { useLocalized, useT } from '../i18n'
import type { WarningSummary } from '../types/api'
import { StatusBadge } from './ui/StatusBadge'

/** Deterministic warning result shown after a check-in, wound note or chat turn. */
export function WarningPanel({ warning }: { warning: WarningSummary }) {
  const t = useT()
  const localized = useLocalized()
  if (!warning.matches.length && !warning.emergency) return null

  return (
    <div className="space-y-2" role="status" aria-live="polite">
      {warning.emergency ? (
        <a href="tel:999" className="flex items-center gap-3 rounded-control bg-danger px-4 py-3 font-semibold text-white">
          <PhoneCall className="h-5 w-5" aria-hidden="true" />
          {t('warn.callNow')}
        </a>
      ) : null}
      {warning.unreviewed ? (
        <p className="rounded-control bg-warning-soft px-3 py-2 text-sm text-warning">{t('warn.unreviewed')}</p>
      ) : null}
      {warning.matches.length ? (
        <ul className="space-y-2">
          {warning.matches.map((match) => (
            <li key={match.code} className="rounded-control border border-line p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <ShieldAlert className="h-4 w-4 text-warning" aria-hidden="true" />
                  {localized(match.title_en, match.title_bn)}
                </p>
                <StatusBadge status={match.level} />
              </div>
              <p className="mt-1 text-sm text-ink-soft">{localized(match.action_en, match.action_bn)}</p>
              {match.description_en || match.description_bn ? (
                <p className="mt-1 text-caption text-ink-soft">
                  <span className="font-medium">{t('warn.why')}: </span>
                  {localized(match.description_en, match.description_bn)}
                </p>
              ) : null}
              {match.source_reference ? (
                <p className="mt-1 text-caption text-ink-faint">{match.source_reference}</p>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="text-caption text-ink-faint">{warning.disclaimer}</p>
    </div>
  )
}
