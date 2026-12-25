import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { CURRENT_TERMS_VERSION, CURRENT_PRIVACY_VERSION } from '../config/legal'
import { CannotFinish } from '../services/ibercivisAccountService'
import IbercivisCallback from './IbercivisCallback'

const complete = vi.fn()
const accept = vi.fn()

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ completeIbercivisSignIn: complete, acceptIbercivisLink: accept }),
}))

async function openOffer() {
  complete.mockResolvedValue({
    link_ticket: 'one-use', email: 'arrival@example.invalid',
    terms_version: CURRENT_TERMS_VERSION, privacy_version: CURRENT_PRIVACY_VERSION,
  })
  render(
    <MemoryRouter initialEntries={['/callback?code=one']}>
      <Routes>
        <Route path="/callback" element={<IbercivisCallback />} />
        <Route path="/login" element={<p>Sign in again</p>} />
        <Route path="/dashboard" element={<p>Account home</p>} />
      </Routes>
    </MemoryRouter>,
  )
  await screen.findByText(/arrival@example.invalid/)
}

describe('linking an existing CitSciSort account', () => {
  it('blocks acceptance if the web app has different legal text', async () => {
    complete.mockResolvedValue({
      link_ticket: 'one-use', email: 'arrival@example.invalid',
      terms_version: 'newer', privacy_version: CURRENT_PRIVACY_VERSION,
    })
    render(<MemoryRouter><IbercivisCallback /></MemoryRouter>)
    expect(await screen.findByRole('alert')).toHaveTextContent(/reload/i)
    expect(screen.queryByRole('button', { name: /accept/i })).toBeNull()
    expect(accept).not.toHaveBeenCalled()
  })

  it('allows declining without completing sign-in', async () => {
    await openOffer()
    expect(screen.getByRole('link', { name: /terms of use/i })).toHaveAttribute('href', '/about?tab=terms')
    expect(screen.getByRole('link', { name: /privacy policy/i })).toHaveAttribute('href', '/about?tab=privacy')
    fireEvent.click(screen.getByRole('button', { name: /decline/i }))
    expect(await screen.findByText('Sign in again')).toBeInTheDocument()
    expect(accept).not.toHaveBeenCalled()
  })

  it('opens the account only after accepting the offer', async () => {
    accept.mockResolvedValue({ user: { pk: 12 } })
    await openOffer()
    fireEvent.click(screen.getByRole('button', { name: /accept/i }))
    expect(await screen.findByText('Account home')).toBeInTheDocument()
    expect(accept).toHaveBeenCalledWith('one-use')
    expect(complete).toHaveBeenCalledTimes(1)
  })
})

describe('coming back without a sign-in', () => {
  it('does not call it an error when the page can no longer finish', async () => {
    complete.mockRejectedValue(new CannotFinish())
    render(<MemoryRouter><IbercivisCallback /></MemoryRouter>)

    expect(await screen.findByRole('alert')).toHaveClass('MuiAlert-colorInfo')
    expect(screen.getByRole('alert')).toHaveTextContent(/can no longer finish.*sign in again/i)
    expect(screen.queryByText('Not signed in')).toBeNull()
  })

  it('says why the sign-in failed', async () => {
    complete.mockRejectedValue(new Error('No thanks'))
    render(<MemoryRouter><IbercivisCallback /></MemoryRouter>)

    expect(await screen.findByRole('alert')).toHaveClass('MuiAlert-colorError')
    expect(screen.getByRole('alert')).toHaveTextContent('No thanks')
    expect(screen.getByText('Not signed in')).toBeInTheDocument()
  })
})
