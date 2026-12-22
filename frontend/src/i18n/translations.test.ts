import { describe, expect, it } from 'vitest'
import { bn, en, interpolate, translate } from './translations'

describe('translation registry', () => {
  it('interpolates named placeholders', () => {
    expect(interpolate('Hello {name}, you have {count} items', { name: 'Rahim', count: 2 })).toBe(
      'Hello Rahim, you have 2 items',
    )
    expect(interpolate('No placeholders')).toBe('No placeholders')
    // unknown placeholders are left untouched rather than dropped
    expect(interpolate('Hello {missing}')).toBe('Hello {missing}')
  })

  it('resolves a key per locale and falls back to English', () => {
    expect(translate('en', 'nav.dashboard')).toBe('Dashboard')
    expect(translate('bn', 'nav.dashboard')).toBe('ড্যাশবোর্ড')
    // a key that only exists in English falls back
    en['test.only-english'] = 'Only English'
    expect(translate('bn', 'test.only-english')).toBe('Only English')
    // an unknown key returns itself so it is visible in the UI
    expect(translate('en', 'nope.nope')).toBe('nope.nope')
    delete en['test.only-english']
  })

  it('has a Bangla translation for every English key', () => {
    const missing = Object.keys(en).filter((key) => !(key in bn))
    expect(missing).toEqual([])
  })

  it('never has a Bangla entry without an English one', () => {
    const extra = Object.keys(bn).filter((key) => !(key in en))
    expect(extra).toEqual([])
  })
})
