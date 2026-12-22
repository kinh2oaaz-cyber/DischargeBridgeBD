import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { StatusBadge } from './StatusBadge'

describe('StatusBadge', () => {
  it('renders a friendly label for known statuses', () => {
    render(<StatusBadge status="urgent_medical_evaluation" />)
    expect(screen.getByText('Urgent - get seen today')).toBeTruthy()
  })

  it('falls back to the humanised status for unknown values', () => {
    render(<StatusBadge status="some_new_state" />)
    expect(screen.getByText('Some new state')).toBeTruthy()
  })

  it('renders nothing without a status', () => {
    const { container } = render(<StatusBadge status={null} />)
    expect(container.firstChild).toBeNull()
  })
})
