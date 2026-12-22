/**
 * Translation registry.
 *
 * Every namespace file in ./namespaces exports `en` and/or `bn` flat
 * dictionaries (keys are dotted, e.g. "nav.dashboard"). They are merged
 * automatically, so a new module only adds its own file and never edits this
 * one. A single file may hold both languages, or a `<name>.bn.ts` sibling can
 * hold the Bangla copy.
 */
import type { Locale } from '../types/api'

interface NamespaceModule {
  en?: Record<string, string>
  bn?: Record<string, string>
}

const modules = import.meta.glob<NamespaceModule>('./namespaces/*.ts', { eager: true })

export const en: Record<string, string> = {}
export const bn: Record<string, string> = {}

for (const mod of Object.values(modules)) {
  Object.assign(en, mod.en ?? {})
  Object.assign(bn, mod.bn ?? {})
}

export const dictionaries: Record<Locale, Record<string, string>> = { en, bn }

/** Interpolate `{name}` placeholders. */
export function interpolate(template: string, vars?: Record<string, string | number>): string {
  if (!vars) return template
  return template.replace(/\{(\w+)\}/g, (match, key: string) =>
    key in vars ? String(vars[key]) : match,
  )
}

/** Resolve a key for a locale, falling back to English, then to the key itself. */
export function translate(
  locale: Locale,
  key: string,
  vars?: Record<string, string | number>,
): string {
  const template = dictionaries[locale][key] ?? en[key] ?? key
  return interpolate(template, vars)
}
