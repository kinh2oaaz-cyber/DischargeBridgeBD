import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { LocaleProvider } from '../i18n/LocaleProvider'
import { WarningPanel } from './WarningPanel'
import type { WarningSummary } from '../types/api'

const emergency: WarningSummary = {
  matches: [
    {
      code: 'emergency-chest-pain',
      level: 'emergency',
      title_en: 'Chest pain or pressure',
      title_bn: 'বুকে ব্যথা বা চাপ',
      action_en: 'Call 999 now.',
      action_bn: 'এখনই ৯৯৯-এ কল করুন।',
      source_reference: null,
      reviewed: false,
    },
  ],
  emergency: true,
  unreviewed: true,
  events_created: 1,
  disclaimer: 'Educational check, not a diagnosis.',
}

describe('WarningPanel', () => {
  it('shows the emergency call action and the matched rule', () => {
    render(
      <LocaleProvider>
        <WarningPanel warning={emergency} />
      </LocaleProvider>,
    )
    const call = screen.getByRole('link', { name: /call 999/i })
    expect(call.getAttribute('href')).toBe('tel:999')
    expect(screen.getByText('Chest pain or pressure')).toBeTruthy()
    expect(screen.getByText('Call 999 now.')).toBeTruthy()
    expect(screen.getByText('Educational check, not a diagnosis.')).toBeTruthy()
  })

  it('renders nothing when there is no match', () => {
    const { container } = render(
      <LocaleProvider>
        <WarningPanel warning={{ ...emergency, matches: [], emergency: false }} />
      </LocaleProvider>,
    )
    expect(container.firstChild).toBeNull()
  })
})
