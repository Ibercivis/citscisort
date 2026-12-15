import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

/**
 * The account page says which Ibercivis account this one signs in with, and
 * says nothing about one when there is none. Changing a setting keeps it, and
 * everything else the page read, though the API answers a change with the
 * editable fields alone.
 */

const profile = vi.hoisted(() => ({ current: {} }))
const updateProfile = vi.hoisted(() => vi.fn())

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: { email: 'ada@example.invalid' }, logout: vi.fn() }),
}))
vi.mock('../components/dashboard/SideMenu', () => ({ default: () => null }))
vi.mock('../services/profileService', () => ({
  default: {
    getProfile: async () => profile.current,
    getCountries: async () => [],
    updateProfile,
  },
}))

const page = async (shown) => {
  profile.current = { email: 'ada@example.invalid', ...shown }
  const { default: AccountSettings } = await import('./AccountSettings')
  render(<MemoryRouter><AccountSettings /></MemoryRouter>)
  await screen.findByText('ada@example.invalid')
}

describe('the account page', () => {
  it('shows the Ibercivis account the person signs in with', async () => {
    await page({ ibercivis_account_id: '9f1b0c7e-0000-4000-8000-000000000001' })

    expect(screen.getByLabelText('Ibercivis account'))
      .toHaveTextContent('9f1b0c7e-0000-4000-8000-000000000001')
  })

  it('shows none for an account with no Ibercivis account', async () => {
    await page({ ibercivis_account_id: null })

    expect(screen.queryByLabelText('Ibercivis account')).not.toBeInTheDocument()
  })

  it('keeps the Ibercivis account and the country once an email preference changes', async () => {
    updateProfile.mockResolvedValue({ activity_emails_opt_in: false, newsletter_opt_in: false })
    await page({
      ibercivis_account_id: '9f1b0c7e-0000-4000-8000-000000000001',
      country_name: 'Spain',
      activity_emails_opt_in: true,
    })

    fireEvent.click(screen.getByRole('switch', { name: /reminder and milestone emails/i }))

    await waitFor(() => expect(updateProfile).toHaveBeenCalled())
    await waitFor(() => expect(
      screen.getByRole('switch', { name: /reminder and milestone emails/i }),
    ).not.toBeChecked())
    expect(screen.getByLabelText('Ibercivis account'))
      .toHaveTextContent('9f1b0c7e-0000-4000-8000-000000000001')
    expect(screen.getByText('Spain')).toBeInTheDocument()
  })
})
