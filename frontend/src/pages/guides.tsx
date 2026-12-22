import { useState } from 'react'
import { BookOpen, Search } from 'lucide-react'
import { Link } from 'react-router-dom'
import { EmptyState, ErrorState, LoadingState } from '../components/ui/feedback'
import { Pagination } from '../components/ui/layout'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useLocalized, useT } from '../i18n'
import { api } from '../services/api'
import type { GuideSummary, Page } from '../types/api'

interface Category {
  category: string
  count: number
}

const PAGE_SIZE = 9

export default function Guides() {
  const t = useT()
  const localized = useLocalized()
  usePageTitle('Recovery guides - DischargeBridge BD')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<string | null>(null)
  const [page, setPage] = useState(1)

  const categories = useAsync(() => api.get<Category[]>('/api/v1/guides/categories'), [])
  const guides = useAsync(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
    if (query) params.set('search', query)
    if (category) params.set('category', category)
    return api.get<Page<GuideSummary>>(`/api/v1/guides?${params.toString()}`)
  }, [query, category, page])

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    setPage(1)
    setQuery(search.trim())
  }

  return (
    <div className="page-container py-10 sm:py-14">
      <header className="max-w-2xl">
        <p className="eyebrow">{t('nav.guides')}</p>
        <h1 className="page-title mt-2">{t('guides.title')}</h1>
        <p className="body-text mt-2">{t('guides.subtitle')}</p>
      </header>

      <form onSubmit={submit} className="mt-8 flex flex-col gap-3 sm:flex-row" role="search">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-faint" aria-hidden="true" />
          <input
            type="search"
            className="input pl-9"
            placeholder={t('guides.searchPlaceholder')}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label={t('common.search')}
          />
        </div>
        <button type="submit" className="btn btn-primary">
          {t('common.search')}
        </button>
      </form>

      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label={t('guides.categories')}>
        <button
          type="button"
          className={category === null ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
          aria-pressed={category === null}
          onClick={() => {
            setCategory(null)
            setPage(1)
          }}
        >
          {t('common.all')}
        </button>
        {(categories.data ?? []).map((item) => (
          <button
            key={item.category}
            type="button"
            className={category === item.category ? 'btn btn-primary min-h-9 px-3' : 'btn btn-secondary min-h-9 px-3'}
            aria-pressed={category === item.category}
            onClick={() => {
              setCategory(item.category)
              setPage(1)
            }}
          >
            {item.category} <span className="tabular opacity-70">{item.count}</span>
          </button>
        ))}
      </div>

      <div className="mt-8">
        {guides.loading ? (
          <LoadingState />
        ) : guides.error ? (
          <ErrorState title={t('common.errorTitle')} message={t('common.errorBody')} onRetry={guides.reload} retryLabel={t('common.retry')} />
        ) : guides.data && guides.data.items.length === 0 ? (
          <EmptyState icon={<BookOpen className="h-8 w-8" />} title={t('guides.empty')} body={t('guides.emptyBody')} />
        ) : (
          <>
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {(guides.data?.items ?? []).map((guide) => (
                <li key={guide.slug}>
                  <Link
                    to={`/guides/${guide.slug}`}
                    className="card flex h-full flex-col gap-2 p-5 transition-shadow hover:shadow-pop"
                  >
                    <span className="badge badge-neutral self-start">{guide.category}</span>
                    <h2 className="text-body font-semibold text-ink">
                      {localized(guide.title_en, guide.title_bn)}
                    </h2>
                    <p className="line-clamp-3 text-sm text-ink-soft">
                      {localized(guide.description_en, guide.description_bn)}
                    </p>
                    <span className="mt-auto pt-2 text-caption text-ink-faint">
                      {guide.review_status === 'approved'
                        ? t('guides.reviewed')
                        : t('guides.pendingReview')}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              pageSize={PAGE_SIZE}
              total={guides.data?.total ?? 0}
              onPage={setPage}
            />
          </>
        )}
      </div>
    </div>
  )
}
