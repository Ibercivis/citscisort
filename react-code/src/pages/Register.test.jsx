import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

/**
 * `Register.jsx` says what the page shows in each state of the setting.
 *
 * **What the page says is not asserted, only what it offers.** The wording of
 * the text beside the Ibercivis button is not settled, and a UX review decides
 * it.
 */

const mockAuth = { register: vi.fn() }
vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ register: mockAuth.register, loginWithGoogle: vi.fn(), isAuthenticated: false }),
}))
vi.mock('../components/GoogleSignInButton', () => ({
  default: ({ label }) => <button type="button">{label}</button>,
}))
// Mutable, because the page is read with the Ibercivis sign-in set up and
// without it. A deployment of this branch has no Ibercivis sign-in until
// somebody sets the four values.
const mockIbercivis = { configured: true }
vi.mock('../services/ibercivisAccountService', () => ({
  isConfigured: () => mockIbercivis.configured,
  startSignIn: vi.fn(),
}))
// `null` until the API has answered.
const mockOptions = { ibercivisAccountOnly: false }
vi.mock('../services/signInOptionsService', () => ({
  useIbercivisAccountOnly: () => mockOptions.ibercivisAccountOnly,
}))

beforeEach(() => {
  mockAuth.register = vi.fn().mockResolvedValue({})
  mockIbercivis.configured = true
  mockOptions.ibercivisAccountOnly = false
})

const page = async () => {
  const { default: Register } = await import('./Register')
  return render(
    <MemoryRouter initialEntries={['/register']}>
      <Routes>
        <Route path="/register" element={<Register />} />
        <Route path="/email-confirmation" element={<p>Check your inbox</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

describe('the sign-up page', () => {
  it('registers a newcomer with an email address and a password', async () => {
    await page()

    type(/^email/i, 'newcomer@example.invalid')
    type(/^password/i, 'a-new-and-long-enough-password')
    type(/^confirm password/i, 'a-new-and-long-enough-password')
    fireEvent.click(screen.getByLabelText(/terms of use/i))
    fireEvent.click(screen.getByLabelText(/privacy policy/i))
    fireEvent.click(screen.getByRole('button', { name: /^sign up$/i }))

    await waitFor(() => expect(screen.getByText('Check your inbox')).toBeInTheDocument())
    expect(mockAuth.register).toHaveBeenCalledWith(
      'newcomer@example.invalid',
      'a-new-and-long-enough-password',
      'a-new-and-long-enough-password',
      '',
      '',
      { newsletter_opt_in: false, activity_emails_opt_in: true },
    )
  })

  it('takes no registration until the Terms and the Privacy Policy are accepted', async () => {
    await page()

    expect(screen.getByRole('button', { name: /^sign up$/i })).toBeDisabled()
  })

  it('still offers Google', async () => {
    await page()

    expect(screen.getByRole('button', { name: /sign up with google/i })).toBeInTheDocument()
  })

  it('offers an Ibercivis account as well', async () => {
    await page()

    expect(screen.getByRole('button', { name: /sign in with ibercivis/i })).toBeInTheDocument()
  })

  it('sends whoever already has an account to the sign-in page', async () => {
    await page()

    expect(screen.getByRole('link', { name: /already have an account/i }))
      .toHaveAttribute('href', '/login')
  })
})

describe('the sign-up page before the API has answered', () => {
  beforeEach(() => {
    mockOptions.ibercivisAccountOnly = null
  })

  it('shows no form the API might refuse', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(0)
    expect(container.querySelectorAll('input[type="password"]')).toHaveLength(0)
  })

  it('does not say that accounts cannot be created, which the answer may contradict', async () => {
    mockIbercivis.configured = false
    await page()

    expect(screen.queryByText(/cannot be created/i)).not.toBeInTheDocument()
  })

  it('offers the Ibercivis button, and says nothing about where accounts come from', async () => {
    await page()

    expect(screen.getByRole('button', { name: /sign in with ibercivis/i })).toBeInTheDocument()
    expect(screen.queryByText(/made with an Ibercivis account/i)).not.toBeInTheDocument()
  })
})

describe('the sign-up page when only an Ibercivis account signs in', () => {
  beforeEach(() => {
    mockOptions.ibercivisAccountOnly = true
  })

  it('asks for no email address', async () => {
    await page()

    expect(screen.queryByLabelText(/^email/i)).not.toBeInTheDocument()
  })

  it('asks for no password', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('input[type="password"]')).toHaveLength(0)
  })

  it('has nothing to submit, and no Google', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(0)
    expect(screen.queryByRole('button', { name: /^sign up$/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /google/i })).not.toBeInTheDocument()
  })

  it('sends a newcomer to Ibercivis instead', async () => {
    await page()

    expect(
      screen.getByRole('button', { name: /sign in with ibercivis/i }),
    ).toBeInTheDocument()
  })

  it('still sends whoever already has an account to the sign-in page', async () => {
    await page()

    expect(screen.getByRole('link', { name: /already have an account/i }))
      .toHaveAttribute('href', '/login')
  })

  it('still links the Terms of Use and the Privacy Policy', async () => {
    await page()

    expect(screen.getByRole('link', { name: /terms of use/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /privacy policy/i })).toBeInTheDocument()
  })
})

describe('the same page where the Ibercivis sign-in is not configured', () => {
  beforeEach(() => {
    mockOptions.ibercivisAccountOnly = true
    mockIbercivis.configured = false
  })

  it('offers no trip it cannot start', async () => {
    await page()

    expect(screen.queryByRole('button', { name: /sign in with ibercivis/i }))
      .not.toBeInTheDocument()
  })

  it('still sends whoever already has an account to the sign-in page', async () => {
    await page()

    expect(screen.getByRole('link', { name: /already have an account/i }))
      .toHaveAttribute('href', '/login')
  })

  it('still offers no form, so nothing replaces the one that went', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(0)
    expect(container.querySelectorAll('input')).toHaveLength(0)
  })
})
