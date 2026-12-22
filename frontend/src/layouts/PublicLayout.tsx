import { useState } from 'react'
import { Menu, PhoneCall, X } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { useAuth } from '../contexts/AuthContext'
import { useT } from '../i18n'

const NAV = [
  { to: '/', key: 'nav.home', end: true },
  { to: '/guides', key: 'nav.guides' },
  { to: '/emergency', key: 'nav.emergency' },
]

export function PublicLayout() {
  const t = useT()
  const { user } = useAuth()
  const [open, setOpen] = useState(false)

  return (
    <div className="flex min-h-screen flex-col bg-canvas">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-control focus:bg-surface focus:px-4 focus:py-2 focus:text-sm focus:font-semibold"
      >{t('common.skipToContent')}</a>
      <header className="sticky top-0 z-40 border-b border-line bg-canvas/90 backdrop-blur">
        <div className="page-container flex h-16 items-center justify-between gap-4">
          <Brand />
          <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `rounded-control px-3 py-2 text-sm font-medium transition-colors ${
                    isActive ? 'bg-primary-soft text-primary-strong' : 'text-ink-soft hover:bg-surface-sunken hover:text-ink'
                  }`
                }
              >
                {t(item.key)}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            <LanguageSwitcher className="hidden sm:inline-flex" />
            {user ? (
              <Link to="/app" className="btn btn-primary hidden sm:inline-flex">
                {t('nav.dashboard')}
              </Link>
            ) : (
              <>
                <Link to="/signin" className="btn btn-ghost hidden sm:inline-flex">
                  {t('nav.signin')}
                </Link>
                <Link to="/signup" className="btn btn-primary hidden sm:inline-flex">
                  {t('nav.signup')}
                </Link>
              </>
            )}
            <button
              type="button"
              className="btn btn-secondary h-10 w-10 p-0 md:hidden"
              onClick={() => setOpen((value) => !value)}
              aria-expanded={open}
              aria-controls="mobile-nav"
              aria-label={open ? t('nav.close') : t('nav.menu')}
            >
              {open ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
            </button>
          </div>
        </div>
        {open ? (
          <div id="mobile-nav" className="border-t border-line bg-canvas md:hidden">
            <nav className="page-container flex flex-col gap-1 py-3" aria-label="Mobile">
              {NAV.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setOpen(false)}
                  className="rounded-control px-3 py-2.5 text-sm font-medium text-ink hover:bg-surface-sunken"
                >
                  {t(item.key)}
                </NavLink>
              ))}
              <div className="mt-2 flex items-center gap-2">
                <LanguageSwitcher />
                {user ? (
                  <Link to="/app" className="btn btn-primary flex-1" onClick={() => setOpen(false)}>
                    {t('nav.dashboard')}
                  </Link>
                ) : (
                  <>
                    <Link to="/signin" className="btn btn-secondary flex-1" onClick={() => setOpen(false)}>
                      {t('nav.signin')}
                    </Link>
                    <Link to="/signup" className="btn btn-primary flex-1" onClick={() => setOpen(false)}>
                      {t('nav.signup')}
                    </Link>
                  </>
                )}
              </div>
            </nav>
          </div>
        ) : null}
      </header>

      <main id="main" className="flex-1">
        <Outlet />
      </main>

      <footer className="mt-auto border-t border-line bg-surface">
        <div className="page-container grid gap-8 py-10 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-2">
            <Brand />
            <p className="text-sm text-ink-soft">{t('app.tagline')}</p>
          </div>
          <div>
            <h2 className="mb-2 text-caption font-semibold uppercase tracking-wider text-ink-soft">{t('footer.product')}</h2>
            <ul className="space-y-1.5 text-sm">
              <li><Link className="link" to="/guides">{t('nav.guides')}</Link></li>
              <li><Link className="link" to="/emergency">{t('nav.emergency')}</Link></li>
              <li><Link className="link" to="/signup">{t('nav.signup')}</Link></li>
            </ul>
          </div>
          <div>
            <h2 className="mb-2 text-caption font-semibold uppercase tracking-wider text-ink-soft">{t('footer.clinicians')}</h2>
            <ul className="space-y-1.5 text-sm">
              <li><Link className="link" to="/signin">Professional sign in</Link></li>
              <li><Link className="link" to="/guides">Clinical library</Link></li>
            </ul>
          </div>
          <div className="space-y-2 text-sm text-ink-soft">
            <h2 className="mb-2 text-caption font-semibold uppercase tracking-wider text-ink-soft">{t('nav.emergency')}</h2>
            <a href="tel:999" className="inline-flex items-center gap-2 font-semibold text-danger">
              <PhoneCall className="h-4 w-4" aria-hidden="true" /> 999 - national emergency service
            </a>
            <p className="text-caption">
              DischargeBridge BD is educational support. It is not a hospital, clinic or emergency service.
            </p>
          </div>
        </div>
        <div className="border-t border-line py-4">
          <p className="page-container text-caption text-ink-soft">
            © {new Date().getFullYear()} DischargeBridge BD · {t('common.disclaimer')}
          </p>
        </div>
      </footer>
    </div>
  )
}

