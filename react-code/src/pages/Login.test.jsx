import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

/**
 * The sign-in page gains a way in and loses nothing. Everybody who already has
 * an account here keeps the email and password they had, with no end date, and
 * Google is where it was.
 */

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn(), loginWithGoogle: vi.fn(), isAuthenticated: false }),
}))
vi.mock('../components/GoogleSignInButton', () => ({
  default: () => <button type="button">Sign in with Google</button>,
}))
vi.mock('../services/ibercivisAccountService', () => ({
  isConfigured: () => true,
  startSignIn: vi.fn(),
}))

const page = async () => {
  const { default: Login } = await import('./Login')
  return render(<MemoryRouter><Login /></MemoryRouter>)
}

describe('the sign-in page', () => {
  it('still takes an email address and a password', async () => {
    const { container } = await page()

    expect(screen.getByLabelText(/^email/i)).toBeInTheDocument()
    expect(container.querySelectorAll('input[type="password"]')).toHaveLength(1)
    expect(screen.getByRole('button', { name: /^sign in$/i })).toBeInTheDocument()
  })

  it('still offers the password reset it always did', async () => {
    await page()

    expect(screen.getByRole('link', { name: /forgot password/i }))
      .toHaveAttribute('href', '/reset-password')
  })

  it('still offers Google', async () => {
    await page()

    expect(screen.getByRole('button', { name: /google/i })).toBeInTheDocument()
  })

  it('offers an Ibercivis account as well', async () => {
    await page()

    expect(
      screen.getByRole('button', { name: /sign in with an ibercivis account/i }),
    ).toBeInTheDocument()
  })

  it('points a newcomer at the page that explains where accounts come from', async () => {
    await page()

    expect(screen.getByRole('link', { name: /new to citscisort/i }))
      .toHaveAttribute('href', '/register')
  })
})
