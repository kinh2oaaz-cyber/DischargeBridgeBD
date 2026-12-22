import { useState, type ComponentType } from 'react'
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  CalendarClock,
  ClipboardCheck,
  FolderHeart,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Pill,
  QrCode,
  ShieldCheck,
  TriangleAlert,
  UserRound,
  Users,
  X,
} from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { useAuth } from '../contexts/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { useT } from '../i18n'
import { api } from '../services/api'
import type { Role } from '../types/api'

interface NavItem {
  to: string
  key: string
  icon: ComponentType<{ className?: string }>
  end?: boolean
  group?: 'secondary'
}

const DASHBOARD: NavItem = { to: '/app', key: 'nav.dashboard', icon: LayoutDashboard, end: true }

// Patient-first structure: five understandable destinations, everything else
// stays reachable under "More" instead of disappearing.
const NAV_BY_ROLE: Record<Role, NavItem[]> = {
  patient: [
    DASHBOARD,
    { to: '/app/recovery', key: 'nav.recovery', icon: Activity },
    { to: '/app/medications', key: 'nav.medications', icon: Pill },
    { to: '/app/caregivers', key: 'nav.family', icon: Users },
    { to: '/app/assistant', key: 'nav.ask', icon: Bot },
    { to: '/app/records', key: 'nav.records', icon: FolderHeart, group: 'secondary' },
    { to: '/app/timeline', key: 'nav.timeline', icon: History, group: 'secondary' },
    { to: '/app/followups', key: 'nav.followups', icon: CalendarClock, group: 'secondary' },
    { to: '/app/tasks', key: 'nav.tasks', icon: ClipboardCheck, group: 'secondary' },
    { to: '/app/warnings', key: 'nav.warnings', icon: TriangleAlert, group: 'secondary' },
    { to: '/app/emergency-card', key: 'nav.emergencyCard', icon: QrCode, group: 'secondary' },
    { to: '/app/notifications', key: 'nav.notifications', icon: Bell, group: 'secondary' },
    { to: '/app/analytics', key: 'nav.analytics', icon: BarChart3, group: 'secondary' },
    { to: '/app/profile', key: 'nav.profile', icon: UserRound, group: 'secondary' },
  ],
  caregiver: [
    DASHBOARD,
    { to: '/app/caregivers', key: 'nav.family', icon: Users },
    { to: '/app/tasks', key: 'nav.tasks', icon: ClipboardCheck },
    { to: '/app/assistant', key: 'nav.ask', icon: Bot },
    { to: '/app/records', key: 'nav.records', icon: FolderHeart, group: 'secondary' },
    { to: '/app/recovery', key: 'nav.recovery', icon: Activity, group: 'secondary' },
    { to: '/app/timeline', key: 'nav.timeline', icon: History, group: 'secondary' },
    { to: '/app/medications', key: 'nav.medications', icon: Pill, group: 'secondary' },
    { to: '/app/followups', key: 'nav.followups', icon: CalendarClock, group: 'secondary' },
    { to: '/app/warnings', key: 'nav.warnings', icon: TriangleAlert, group: 'secondary' },
    { to: '/app/notifications', key: 'nav.notifications', icon: Bell, group: 'secondary' },
    { to: '/app/profile', key: 'nav.profile', icon: UserRound, group: 'secondary' },
  ],
  professional: [
    DASHBOARD,
    { to: '/app/records', key: 'nav.records', icon: FolderHeart },
    { to: '/app/warnings', key: 'nav.warnings', icon: TriangleAlert },
    { to: '/app/analytics', key: 'nav.analytics', icon: BarChart3 },
    { to: '/app/notifications', key: 'nav.notifications', icon: Bell },
    { to: '/app/profile', key: 'nav.profile', icon: UserRound },
  ],
  hospital_admin: [
    DASHBOARD,
    { to: '/app/analytics', key: 'nav.analytics', icon: BarChart3 },
    { to: '/app/profile', key: 'nav.profile', icon: UserRound },
  ],
  system_admin: [
    DASHBOARD,
    { to: '/app/admin', key: 'nav.admin', icon: ShieldCheck },
    { to: '/app/analytics', key: 'nav.analytics', icon: BarChart3 },
    { to: '/app/notifications', key: 'nav.notifications', icon: Bell },
    { to: '/app/profile', key: 'nav.profile', icon: UserRound },
  ],
}

export function AppLayout() {
  const t = useT()
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)

  const unread = useAsync(
    () => api.get<{ count: number }>('/api/v1/notifications/unread-count'),
    [location.pathname],
  )

  if (!user) return null
  const items = NAV_BY_ROLE[user.role] ?? [DASHBOARD]
  const initials = user.full_name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')

  const onSignOut = async () => {
    await signOut()
    navigate('/')
  }

  const renderItem = (item: NavItem) => (
    <NavLink
      key={item.to}
      to={item.to}
      end={item.end}
      onClick={() => setMenuOpen(false)}
      className={({ isActive }) =>
        `flex min-h-10 items-center gap-3 rounded-control px-3 text-sm font-medium transition-colors ${
          isActive ? 'bg-primary-soft text-primary-strong' : 'text-ink-soft hover:bg-surface-sunken hover:text-ink'
        }`
      }
    >
      <item.icon className="h-[18px] w-[18px] shrink-0" />
      {t(item.key)}
    </NavLink>
  )

  const primaryItems = items.filter((item) => item.group !== 'secondary')
  const secondaryItems = items.filter((item) => item.group === 'secondary')

  const nav = (
    <nav className="flex flex-col gap-0.5" aria-label="Application">
      {primaryItems.map(renderItem)}
      {secondaryItems.length ? (
        <>
          <p className="mb-1 mt-4 px-3 text-caption font-semibold uppercase tracking-wider text-ink-faint">
            {t('nav.more')}
          </p>
          {secondaryItems.map(renderItem)}
        </>
      ) : null}
    </nav>
  )

  return (
    <div className="min-h-screen bg-canvas">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-control focus:bg-surface focus:px-4 focus:py-2 focus:text-sm focus:font-semibold"
      >{t('common.skipToContent')}</a>

      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-line bg-surface px-4 py-5 lg:flex">
        <div className="mb-6 px-2">
          <Brand to="/app" />
        </div>
        <div className="flex-1 overflow-y-auto">{nav}</div>
        <div className="mt-4 space-y-2 border-t border-line pt-4">
          <Link to="/emergency" className="flex min-h-10 items-center gap-3 rounded-control px-3 text-sm font-medium text-danger hover:bg-danger-soft">
            <TriangleAlert className="h-[18px] w-[18px]" />
            {t('nav.emergency')}
          </Link>
          <button
            type="button"
            onClick={onSignOut}
            className="flex min-h-10 w-full items-center gap-3 rounded-control px-3 text-sm font-medium text-ink-soft hover:bg-surface-sunken hover:text-ink"
          >
            <LogOut className="h-[18px] w-[18px]" />
            {t('nav.signout')}
          </button>
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-line bg-canvas/90 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-2 lg:hidden">
            <button
              type="button"
              className="btn btn-secondary h-10 w-10 p-0"
              onClick={() => setMenuOpen((value) => !value)}
              aria-expanded={menuOpen}
              aria-controls="app-mobile-nav"
              aria-label={menuOpen ? t('nav.close') : t('nav.menu')}
            >
              {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <Brand to="/app" compact />
          </div>
          <div className="hidden text-sm text-ink-soft lg:block">
            {t('common.disclaimer')}
          </div>
          <div className="flex items-center gap-2">
            <LanguageSwitcher className="hidden sm:inline-flex" />
            <Link
              to="/app/notifications"
              className="btn btn-secondary relative h-10 w-10 p-0"
              aria-label={`${t('nav.notifications')}${unread.data?.count ? ` (${unread.data.count} unread)` : ''}`}
            >
              <Bell className="h-5 w-5" aria-hidden="true" />
              {unread.data && unread.data.count > 0 ? (
                <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full bg-danger px-1 text-[0.65rem] font-bold text-white tabular">
                  {unread.data.count > 9 ? '9+' : unread.data.count}
                </span>
              ) : null}
            </Link>
            <div className="flex items-center gap-2 rounded-full border border-line bg-surface py-1 pl-1 pr-3">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-primary-soft text-xs font-bold text-primary-strong" aria-hidden="true">
                {initials || 'U'}
              </span>
              <span className="hidden max-w-32 truncate text-sm font-medium sm:block">{user.full_name}</span>
            </div>
          </div>
        </header>

        {menuOpen ? (
          <div id="app-mobile-nav" className="border-b border-line bg-surface px-4 py-3 lg:hidden">
            {nav}
            <div className="mt-3 flex items-center justify-between border-t border-line pt-3">
              <LanguageSwitcher />
              <button type="button" onClick={onSignOut} className="btn btn-ghost">
                <LogOut className="h-4 w-4" /> {t('nav.signout')}
              </button>
            </div>
          </div>
        ) : null}

        <main id="main" className="px-4 py-6 sm:px-6 sm:py-8">
          <div className="mx-auto w-full max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}

