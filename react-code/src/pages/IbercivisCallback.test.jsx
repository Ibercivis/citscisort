import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import IbercivisCallback from './IbercivisCallback'

const complete = vi.fn()
const accept = vi.fn()

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ completeIbercivisSignIn: complete, acceptIbercivisLink: accept }),
}))

async function openOffer() {
  complete.mockResolvedValue({
    link_ticket: 'one-use', email: 'arrival@example.invalid',
    terms_version: '04-26', privacy_version: '04-26',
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
