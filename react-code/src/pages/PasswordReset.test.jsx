import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

/**
 * The two password reset pages: asking for a link, and following one. With
 * the API's `IBERCIVIS_ACCOUNT_ONLY` on, the API refuses both, so the pages
 * offer no form and send the person to the sign-in page instead.
 */

vi.mock('../services/passwordResetService', () => ({
  default: { requestReset: vi.fn(), confirmReset: vi.fn() },
}))
const mockOptions = { ibercivisAccountOnly: false }
vi.mock('../services/signInOptionsService', () => ({
  useIbercivisAccountOnly: () => mockOptions.ibercivisAccountOnly,
}))

beforeEach(() => {
  mockOptions.ibercivisAccountOnly = false
})

const asking = async () => {
  const { default: RequestPasswordReset } = await import('./RequestPasswordReset')
  return render(<MemoryRouter><RequestPasswordReset /></MemoryRouter>)
}

const following = async () => {
  const { default: ConfirmPasswordReset } = await import('./ConfirmPasswordReset')
  return render(
    <MemoryRouter initialEntries={['/reset-password/a/b-c']}>
      <Routes>
        <Route path="/reset-password/:uid/:token" element={<ConfirmPasswordReset />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe.each([
  ['asking for a reset link', asking],
  ['following a reset link', following],
])('%s', (_name, page) => {
  it('offers its form while other ways in are open', async () => {
    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(1)
  })

  it('offers no form when only an Ibercivis account signs in', async () => {
    mockOptions.ibercivisAccountOnly = true

    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(0)
    expect(container.querySelectorAll('input')).toHaveLength(0)
    expect(screen.getByRole('link', { name: /sign in/i })).toHaveAttribute('href', '/login')
  })

  it('promises no reset when only an Ibercivis account signs in', async () => {
    mockOptions.ibercivisAccountOnly = true

    await page()

    expect(screen.queryByText(/send you a link|enter your new password/i)).toBeNull()
  })

  it('offers no form before the API has said which', async () => {
    mockOptions.ibercivisAccountOnly = null

    const { container } = await page()

    expect(container.querySelectorAll('form')).toHaveLength(0)
  })
})
