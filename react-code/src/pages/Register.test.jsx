import { describe, expect, it, vi } from 'vitest'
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
vi.mock('../services/ibercivisAccountService', () => ({
  isConfigured: () => true,
  startSignIn: vi.fn(),
}))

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
