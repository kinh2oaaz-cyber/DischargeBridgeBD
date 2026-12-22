import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Markdown } from './Markdown'

describe('Markdown', () => {
  it('renders headings, lists and bold text', () => {
    const { container } = render(
      <Markdown text={'## The first days\n\nRest and drink **fluids**.\n\n- water\n- soup'} />,
    )
    expect(screen.getByRole('heading', { level: 2 }).textContent).toBe('The first days')
    expect(container.querySelector('strong')?.textContent).toBe('fluids')
    const items = container.querySelectorAll('li')
    expect(Array.from(items).map((item) => item.textContent)).toEqual(['water', 'soup'])
  })

  it('joins wrapped paragraph lines', () => {
    const { container } = render(<Markdown text={'one line\nsecond line'} />)
    expect(container.querySelector('p')?.textContent).toBe('one line second line')
  })

  it('never injects HTML from the content', () => {
    const { container } = render(
      <Markdown text={'<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>'} />,
    )
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('img')).toBeNull()
    expect(container.textContent).toContain('<script>alert(1)</script>')
  })
})
