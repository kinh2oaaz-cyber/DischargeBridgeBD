import { ArrowLeft, CalendarCheck, ExternalLink, ShieldAlert } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { Markdown } from '../components/Markdown'
import { ErrorState, LoadingState } from '../components/ui/feedback'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useLocalized, useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type { Guide } from '../types/api'

export default function GuideDetail() {
  const { slug = '' } = useParams()
  const t = useT()
  const localized = useLocalized()
  const guide = useAsync(() => api.get<Guide>(`/api/v1/guides/${encodeURIComponent(slug)}`), [slug])
  usePageTitle(
    guide.data ? `${localized(guide.data.title_en, guide.data.title_bn)} - DischargeBridge BD` : 'Recovery guide',
  )

  if (guide.loading) return <div className="page-container py-14"><LoadingState /></div>
  if (guide.error || !guide.data) {
    return (
      <div className="page-container py-14">
        <ErrorState
          title={t('common.notFound')}
          message={errorText(guide.error)}
          onRetry={guide.reload}
          retryLabel={t('common.retry')}
        />
      </div>
    )
  }

  const data = guide.data
  const title = localized(data.title_en, data.title_bn)
  const description = localized(data.description_en, data.description_bn)
  const content = localized(data.content_en, data.content_bn)

  return (
    <article className="page-container max-w-3xl py-10 sm:py-14">
      <Link to="/guides" className="mb-6 inline-flex items-center gap-2 text-sm font-medium text-primary">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> {t('nav.guides')}
      </Link>

      <header className="space-y-3 border-b border-line pb-6">
        <div className="flex flex-wrap items-center gap-2">
          <span className="badge badge-neutral">{data.category}</span>
          <StatusBadge status={data.review_status} />
        </div>
        <h1 className="font-display text-3xl font-semibold leading-tight text-ink sm:text-4xl">{title}</h1>
        <p className="text-base text-ink-soft">{description}</p>
        <p className="flex items-center gap-2 text-caption text-ink-faint">
          <CalendarCheck className="h-4 w-4" aria-hidden="true" />
          {data.last_reviewed_at
            ? t('guides.lastReviewed', { date: data.last_reviewed_at.slice(0, 10) })
            : t('guides.pendingReview')}
        </p>
      </header>

      {data.warnings.length ? (
        <aside className="mt-6 rounded-card bg-warning-soft p-4 text-warning" aria-label={t('guides.cautions')}>
          <p className="flex items-center gap-2 text-sm font-semibold">
            <ShieldAlert className="h-4 w-4" aria-hidden="true" /> {t('guides.cautions')}
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-6 text-sm">
            {data.warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        </aside>
      ) : null}

      <div className="mt-8">
        <Markdown text={content} />
      </div>

      {data.sources.length ? (
        <section className="mt-10 border-t border-line pt-6" aria-label={t('guides.sources')}>
          <h2 className="mb-3 text-body font-semibold text-ink">{t('guides.sources')}</h2>
          <ul className="space-y-2 text-sm">
            {data.sources.map((source) => (
              <li key={source.id} className="text-ink-soft">
                {source.url ? (
                  <a href={source.url} target="_blank" rel="noreferrer noopener" className="link inline-flex items-center gap-1">
                    {source.title} <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                  </a>
                ) : (
                  source.title
                )}
                {source.reference_text ? <span className="block text-caption text-ink-faint">{source.reference_text}</span> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <p className="mt-10 rounded-control bg-surface-sunken p-4 text-caption text-ink-soft">
        {t('common.disclaimer')}
      </p>
    </article>
  )
}
