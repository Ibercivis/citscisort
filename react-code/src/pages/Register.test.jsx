import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

/**
 * CitSciSort's own sign-up form is gone from the web, and newcomers are sent
 * to Ibercivis. This is the half of the change nothing on the server can see,
 * so it is asserted here.
 */

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ isAuthenticated: false }),
}))
// Mutable, because the page has to be read in both states: the sign-in
// switched on, and the sign-in not configured, which is what a deployment of
// this branch gets until somebody sets the four values.
const mockIbercivis = { configured: true }
vi.mock('../services/ibercivisAccountService', () => ({
  isConfigured: () => mockIbercivis.configured,
  startSignIn: vi.fn(),
}))

beforeEach(() => {
  mockIbercivis.configured = true
})

const page = async () => {
  const { default: Register } = await import('./Register')
  return render(<MemoryRouter><Register /></MemoryRouter>)
}

describe('the page that used to take registrations', () => {
  it('asks for no email address', async () => {
    await page()

    expect(screen.queryByLabelText(/^email/i)).not.toBeInTheDocument()
  })

  it('asks for no password', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('input[type="password"]')).toHaveLength(0)
  })

  it('has nothing to submit', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(0)
    expect(screen.queryByRole('button', { name: /^sign up$/i })).not.toBeInTheDocument()
  })

  it('sends a newcomer to Ibercivis instead', async () => {
    await page()

    expect(
      screen.getByRole('button', { name: /continue with an ibercivis account/i }),
    ).toBeInTheDocument()
  })

  it('says why, in a sentence a newcomer can act on', async () => {
    await page()

    expect(screen.getByText(/no longer has a\s+sign-up form of its own/i)).toBeInTheDocument()
  })

  it('tells whoever already has an account that nothing changes for them', async () => {
    await page()

    expect(screen.getByText(/Nothing changes for you/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^sign in$/i })).toHaveAttribute('href', '/login')
  })

  it('still links the Terms of Use and the Privacy Policy', async () => {
    await page()

    expect(screen.getByRole('link', { name: /terms of use/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /privacy policy/i })).toBeInTheDocument()
  })
})

describe('the same page where the Ibercivis sign-in is not configured', () => {
  beforeEach(() => {
    mockIbercivis.configured = false
  })

  it('promises no trip it cannot start', async () => {
    await page()

    expect(screen.queryByRole('button', { name: /continue with an ibercivis account/i }))
      .not.toBeInTheDocument()
    expect(screen.queryByText(/You will be taken to Ibercivis/i)).not.toBeInTheDocument()
  })

  it('says instead that no account can be made here', async () => {
    await page()

    expect(screen.getByText(/New accounts cannot be created on this site/i)).toBeInTheDocument()
  })

  it('still sends whoever already has an account to the sign-in page', async () => {
    await page()

    expect(screen.getByRole('link', { name: /^sign in$/i })).toHaveAttribute('href', '/login')
  })

  it('still offers no form, so nothing replaces the one that went', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(0)
    expect(container.querySelectorAll('input')).toHaveLength(0)
  })
})
