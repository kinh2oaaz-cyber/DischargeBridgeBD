import { Compass } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useT } from '../i18n'

export default function NotFound() {
  const t = useT()
  return (
    <div className="page-container flex min-h-[50vh] flex-col items-center justify-center gap-4 py-16 text-center">
      <Compass className="h-10 w-10 text-ink-faint" aria-hidden="true" />
      <h1 className="font-display text-3xl font-semibold text-ink">404</h1>
      <p className="max-w-md text-sm text-ink-soft">{t('common.notFound')}</p>
      <Link to="/" className="btn btn-primary">
        {t('nav.home')}
      </Link>
    </div>
  )
}
