import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

/**
 * The sign-in page in both states of the API's `IBERCIVIS_ACCOUNT_ONLY`. Off,
 * it gains a way in and loses nothing: the email and password, the reset and
 * Google are where they were. On, an Ibercivis account is all it offers.
 */

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn(), loginWithGoogle: vi.fn(), isAuthenticated: false }),
}))
vi.mock('../components/GoogleSignInButton', () => ({
  default: () => <button type="button">Sign in with Google</button>,
}))
const mockService = { configured: true }
vi.mock('../services/ibercivisAccountService', () => ({
  isConfigured: () => mockService.configured,
  startSignIn: vi.fn(),
}))
// `null` until the API has answered.
const mockOptions = { ibercivisAccountOnly: false }
vi.mock('../services/signInOptionsService', () => ({
  useIbercivisAccountOnly: () => mockOptions.ibercivisAccountOnly,
}))

beforeEach(() => {
  mockOptions.ibercivisAccountOnly = false
  mockService.configured = true
})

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
      screen.getByRole('button', { name: /sign in with ibercivis/i }),
    ).toBeInTheDocument()
  })

  it('points a newcomer at the page that explains where accounts come from', async () => {
    await page()

    expect(screen.getByRole('link', { name: /have an account\? sign up/i }))
      .toHaveAttribute('href', '/register')
  })
})

describe('the sign-in page when only an Ibercivis account signs in', () => {
  beforeEach(() => {
    mockOptions.ibercivisAccountOnly = true
  })

  it('asks for no email address and no password', async () => {
    const { container } = await page()

    expect(screen.queryByLabelText(/^email/i)).not.toBeInTheDocument()
    expect(container.querySelectorAll('input[type="password"]')).toHaveLength(0)
    expect(screen.queryByRole('button', { name: /^sign in$/i })).not.toBeInTheDocument()
  })

  it('offers no password reset', async () => {
    await page()

    expect(screen.queryByRole('link', { name: /forgot password/i })).not.toBeInTheDocument()
  })

  it('offers no Google', async () => {
    await page()

    expect(screen.queryByRole('button', { name: /google/i })).not.toBeInTheDocument()
  })

  it('offers an Ibercivis account', async () => {
    await page()

    expect(
      screen.getByRole('button', { name: /sign in with ibercivis/i }),
    ).toBeInTheDocument()
  })

  it('says signing in is unavailable when this build cannot offer it', async () => {
    mockService.configured = false

    await page()

    expect(screen.getByRole('alert')).toHaveTextContent(/not available/i)
  })
})

describe('the sign-in page before the API has said which', () => {
  beforeEach(() => {
    mockOptions.ibercivisAccountOnly = null
  })

  it('shows no password form that might be refused', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('input[type="password"]')).toHaveLength(0)
    expect(screen.queryByRole('button', { name: /google/i })).not.toBeInTheDocument()
  })

  it('already offers an Ibercivis account, which works either way', async () => {
    await page()

    expect(
      screen.getByRole('button', { name: /sign in with ibercivis/i }),
    ).toBeInTheDocument()
  })
})
