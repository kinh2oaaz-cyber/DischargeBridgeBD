import {
  ArrowRight,
  BookOpenCheck,
  CalendarClock,
  FileText,
  HeartPulse,
  Lock,
  Languages,
  PhoneCall,
  Pill,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  UserRoundCheck,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useLocalized, useT } from '../i18n'
import { api } from '../services/api'
import type { GuideSummary, Page } from '../types/api'

export default function Home() {
  const t = useT()
  const localized = useLocalized()
  usePageTitle('DischargeBridge BD - From Hospital to Home, Safely', t('app.description'))

  const guides = useAsync(
    () => api.get<Page<GuideSummary>>('/api/v1/guides?page_size=3'),
    [],
  )

  const features = [
    { icon: FileText, title: t('home.f1.title'), body: t('home.f1.body') },
    { icon: Pill, title: t('home.f2.title'), body: t('home.f2.body') },
    { icon: TriangleAlert, title: t('home.f3.title'), body: t('home.f3.body') },
  ]

  const steps = [
    { title: t('home.step1.title'), body: t('home.step1.body') },
    { title: t('home.step2.title'), body: t('home.step2.body') },
    { title: t('home.step3.title'), body: t('home.step3.body') },
  ]

  return (
    <div>
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-line">
        <div className="page-container grid items-center gap-10 py-14 sm:py-20 lg:grid-cols-[1.15fr_0.85fr]">
          <div className="animate-fade-up">
            <p className="eyebrow">{t('home.eyebrow')}</p>
            <h1 className="mt-3 max-w-2xl font-display text-4xl font-semibold leading-[1.08] tracking-tight text-ink sm:text-5xl">
              {t('home.title')}
            </h1>
            <p className="mt-4 max-w-xl text-base text-ink-soft sm:text-lg">{t('home.subtitle')}</p>
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link to="/signup" className="btn btn-primary min-h-11 px-5">
                {t('home.ctaPrimary')} <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <Link to="/guides" className="btn btn-secondary min-h-11 px-5">
                <BookOpenCheck className="h-4 w-4" aria-hidden="true" /> {t('home.ctaSecondary')}
              </Link>
            </div>
            <div className="mt-8 flex items-start gap-3 rounded-card border border-danger/20 bg-danger-soft p-4 text-danger">
              <PhoneCall className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div className="text-sm">
                <p className="font-semibold">{t('home.emergencyTitle')}</p>
                <p>{t('home.emergencyBody')}</p>
                <a href="tel:999" className="mt-1 inline-block font-bold underline underline-offset-2">
                  999
                </a>
              </div>
            </div>
          </div>

          {/* Illustrative care-plan card, drawn with the real design tokens */}
          <div className="relative hidden lg:block" aria-hidden="true">
            <div className="card card-pad rotate-1 space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-ink">Discharge summary</span>
                <span className="badge badge-warning">Needs review</span>
              </div>
              <div className="space-y-2">
                <div className="h-2.5 w-3/4 rounded-full bg-surface-sunken" />
                <div className="h-2.5 w-1/2 rounded-full bg-surface-sunken" />
              </div>
              <div className="space-y-2 rounded-control bg-primary-soft p-3">
                <p className="flex items-center gap-2 text-sm font-medium text-primary-strong">
                  <Pill className="h-4 w-4" /> Tab. Amoxicillin 500 mg
                </p>
                <p className="text-caption text-ink-soft">Three times daily · 5 days · source-linked</p>
              </div>
              <div className="flex items-center gap-2 rounded-control border border-line p-3">
                <CalendarClock className="h-4 w-4 text-primary" />
                <span className="text-sm text-ink">Follow-up · 13 Jan 2026</span>
              </div>
              <div className="flex gap-2">
                <span className="btn btn-primary flex-1">Confirm plan</span>
                <span className="btn btn-secondary">Edit</span>
              </div>
            </div>
            <div className="card absolute -bottom-6 -left-6 flex items-center gap-2 p-3 shadow-pop">
              <ShieldCheck className="h-5 w-5 text-success" />
              <span className="text-caption font-medium text-ink">Only you decide who sees this</span>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="page-container py-14 sm:py-16">
        <h2 className="section-title max-w-xl">{t('home.features.title')}</h2>
        <div className="mt-8 grid gap-4 sm:grid-cols-3">
          {features.map((feature) => (
            <article key={feature.title} className="card card-pad space-y-3">
              <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary-soft text-primary-strong">
                <feature.icon className="h-5 w-5" aria-hidden="true" />
              </span>
              <h3 className="text-body font-semibold text-ink">{feature.title}</h3>
              <p className="text-sm text-ink-soft">{feature.body}</p>
            </article>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section className="border-y border-line bg-surface">
        <div className="page-container py-14 sm:py-16">
          <h2 className="section-title">{t('home.how.title')}</h2>
          <ol className="mt-8 grid gap-6 sm:grid-cols-3">
            {steps.map((step, index) => (
              <li key={step.title} className="relative space-y-2 pl-12">
                <span className="absolute left-0 top-0 grid h-9 w-9 place-items-center rounded-full bg-primary font-semibold text-white tabular">
                  {index + 1}
                </span>
                <h3 className="text-body font-semibold text-ink">{step.title}</h3>
                <p className="text-sm text-ink-soft">{step.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Guides preview */}
      <section className="page-container py-14 sm:py-16">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="section-title">{t('home.guides.title')}</h2>
            <p className="mt-1 text-sm text-ink-soft">{t('home.guides.subtitle')}</p>
          </div>
          <Link to="/guides" className="btn btn-ghost">
            {t('home.guides.cta')} <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          {(guides.data?.items ?? []).map((guide) => (
            <Link key={guide.slug} to={`/guides/${guide.slug}`} className="card card-pad group space-y-2 transition-shadow hover:shadow-pop">
              <span className="badge badge-neutral">{guide.category}</span>
              <h3 className="text-body font-semibold text-ink group-hover:text-primary-strong">
                {localized(guide.title_en, guide.title_bn)}
              </h3>
              <p className="line-clamp-3 text-sm text-ink-soft">
                {localized(guide.description_en, guide.description_bn)}
              </p>
            </Link>
          ))}
          {guides.loading ? (
            <>
              <div className="skeleton h-40" />
              <div className="skeleton h-40" />
              <div className="skeleton h-40" />
            </>
          ) : null}
        </div>
      </section>

      {/* Trust */}
      <section className="border-t border-line bg-primary text-white">
        <div className="page-container grid gap-8 py-14 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { icon: Lock, title: t('home.trust1.title'), body: t('home.trust1.body') },
            { icon: UserRoundCheck, title: t('home.trust2.title'), body: t('home.trust2.body') },
            { icon: Languages, title: t('home.trust3.title'), body: t('home.trust3.body') },
            { icon: Sparkles, title: t('home.trust4.title'), body: t('home.trust4.body') },
          ].map((item) => (
            <div key={item.title} className="space-y-2">
              <item.icon className="h-6 w-6 text-white/85" aria-hidden="true" />
              <h3 className="font-semibold">{item.title}</h3>
              <p className="text-sm text-white/80">{item.body}</p>
            </div>
          ))}
        </div>
        <div className="border-t border-white/15">
          <div className="page-container flex flex-wrap items-center justify-between gap-4 py-8">
            <p className="max-w-lg text-sm text-white/85">{t('common.disclaimer')}</p>
            <Link to="/signup" className="btn min-h-11 bg-white px-5 text-primary-strong hover:bg-primary-soft">
              <HeartPulse className="h-4 w-4" aria-hidden="true" /> {t('home.ctaPrimary')}
            </Link>
          </div>
        </div>
      </section>
    </div>
  )
}
