import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { StatusBanner } from './StatusBanner'

describe('StatusBanner component', () => {
  it('renders title and JSX text children', () => {
    render(
      <StatusBanner tone="error" title="Request failed">
        Network connection timed out
      </StatusBanner>
    )

    expect(screen.getByText('Request failed')).toBeDefined()
    expect(screen.getByText('Network connection timed out')).toBeDefined()
  })

  it('renders without children when children prop is omitted', () => {
    const { container } = render(<StatusBanner tone="info" title="Informational title only" />)

    expect(screen.getByText('Informational title only')).toBeDefined()
    expect(container.querySelectorAll('p').length).toBe(1)
  })

  it('applies corresponding tone styles', () => {
    const { container: errorContainer } = render(
      <StatusBanner tone="error" title="Error">
        Error detail
      </StatusBanner>
    )
    expect(errorContainer.firstElementChild?.className).toContain('border-red-800')

    const { container: warnContainer } = render(
      <StatusBanner tone="warn" title="Warning">
        Warning detail
      </StatusBanner>
    )
    expect(warnContainer.firstElementChild?.className).toContain('border-amber-800')

    const { container: okContainer } = render(
      <StatusBanner tone="ok" title="Success">
        Success detail
      </StatusBanner>
    )
    expect(okContainer.firstElementChild?.className).toContain('border-teal-800')
  })
})
