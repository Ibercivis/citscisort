import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'

/**
 * The button: offered when the service is configured, absent when it is not.
 *
 * **The sentence beside it is deliberately not asserted.** Its wording is not
 * settled -- a UX review owns it -- and a test that matched the words would
 * freeze them while saying it had checked the promise. What the person is told
 * before pressing is checked by hand, by whoever the pull request names.
 */

const startSignIn = vi.fn()

async function button({ configured = true } = {}) {
  vi.resetModules()
  vi.doMock('../services/ibercivisAccountService', () => ({
    isConfigured: () => configured,
    startSignIn,
  }))
  vi.doMock('../services/signInOptionsService', () => ({
    useIbercivisAccountOnly: () => false,
  }))
  const { default: IbercivisSignInButton } = await import('./IbercivisSignInButton')
  return render(<IbercivisSignInButton />)
}

describe('the Ibercivis sign-in button', () => {
  it('is offered when the service is configured', async () => {
    await button()

    expect(screen.getByRole('button', { name: /sign in with ibercivis/i })).toBeInTheDocument()
  })

  it('is not shown at all when it is not configured', async () => {
    const { container } = await button({ configured: false })

    expect(container).toBeEmptyDOMElement()
  })
})
