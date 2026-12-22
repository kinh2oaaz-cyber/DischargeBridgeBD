import type { ReactNode } from 'react'
import { LocaleContext, useLocaleState } from './index'

/** Component-only file so Vite fast refresh never invalidates the i18n hooks. */
export function LocaleProvider({ children }: { children: ReactNode }) {
  const value = useLocaleState()
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>
}
