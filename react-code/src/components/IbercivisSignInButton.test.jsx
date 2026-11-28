import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'

/**
 * The button, and the sentence beside it.
 *
 * The sentence has to be read before the button is pressed: an Ibercivis
 * account here is a *separate* account. Said afterwards it is no use, so it is
 * asserted here.
 */

const startSignIn = vi.fn()

async function button({ configured = true } = {}) {
  vi.resetModules()
  vi.doMock('../services/ibercivisAccountService', () => ({
    isConfigured: () => configured,
    startSignIn,
  }))
  const { default: IbercivisSignInButton } = await import('./IbercivisSignInButton')
  return render(<IbercivisSignInButton />)
}

describe('the Ibercivis sign-in button', () => {
  it('is offered when the service is configured', async () => {
    await button()

    expect(screen.getByRole('button', { name: /ibercivis account/i })).toBeInTheDocument()
  })

  it('is not shown at all when it is not configured', async () => {
    const { container } = await button({ configured: false })

    expect(container).toBeEmptyDOMElement()
  })

  it('says the account it creates here is a separate one', async () => {
    await button()

    expect(screen.getByText(/separate/i)).toBeInTheDocument()
  })

  it('says the earlier classifications do not come with it', async () => {
    await button()

    expect(screen.getByText(/none of your earlier\s+classifications/i)).toBeInTheDocument()
  })

  it('says what to do instead when the address already has an account here', async () => {
    await button()

    expect(
      screen.getByText(/already has an account here, sign in\s+with your email and password/i),
    ).toBeInTheDocument()
  })
})
