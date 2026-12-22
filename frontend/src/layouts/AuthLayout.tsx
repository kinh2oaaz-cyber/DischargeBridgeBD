import type { ReactNode } from 'react'
import { ShieldCheck, Stethoscope, Languages } from 'lucide-react'
import { Brand } from '../components/Brand'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { useT } from '../i18n'

/** Centred card layout for sign-in / sign-up / password pages. */
export function AuthLayout({ children }: { children: ReactNode }) {
  const t = useT()
  return (
    <div className="grid min-h-screen bg-canvas lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <div className="flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <Brand />
          <LanguageSwitcher />
        </div>
        <div className="flex flex-1 items-center justify-center py-10">
          <div className="w-full max-w-md">{children}</div>
        </div>
        <p className="text-caption text-ink-soft">{t('common.disclaimer')}</p>
      </div>

      <aside className="hidden flex-col justify-end gap-6 bg-primary p-12 text-white lg:flex" aria-hidden="true">
        <h2 className="max-w-md font-display text-4xl leading-tight">{t('app.tagline')}</h2>
        <p className="max-w-md text-white/85">{t('app.description')}</p>
        <ul className="mt-4 space-y-3 text-sm text-white/90">
          <li className="flex items-center gap-3">
            <ShieldCheck className="h-5 w-5" /> Your records stay private: only you decide who can see them.
          </li>
          <li className="flex items-center gap-3">
            <Stethoscope className="h-5 w-5" /> Verified professionals review clinical content.
          </li>
          <li className="flex items-center gap-3">
            <Languages className="h-5 w-5" /> English and বাংলা, everywhere.
          </li>
        </ul>
      </aside>
    </div>
  )
}
