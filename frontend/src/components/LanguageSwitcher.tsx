import { useLocale } from '../i18n'

/** Compact EN / বাংলা segmented control. */
export function LanguageSwitcher({ className = '' }: { className?: string }) {
  const { locale, setLocale } = useLocale()
  return (
    <div
      className={`inline-flex items-center rounded-full border border-line bg-surface p-0.5 ${className}`}
      role="group"
      aria-label="Language"
    >
      {(['en', 'bn'] as const).map((code) => (
        <button
          key={code}
          type="button"
          onClick={() => setLocale(code)}
          aria-pressed={locale === code}
          className={`min-h-9 rounded-full px-3 text-caption font-semibold transition-colors ${
            locale === code ? 'bg-primary text-white' : 'text-ink-soft hover:text-ink'
          }`}
        >
          {code === 'en' ? 'EN' : 'বাংলা'}
        </button>
      ))}
    </div>
  )
}
