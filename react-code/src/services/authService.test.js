import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * Signing out: the API deletes its token, and an account that signed in with
 * Ibercivis is answered with where to end that session too. These go through
 * the real `api` instance, so what is asserted is the request that leaves.
 */

import api from './api'
import authService from './authService'

const SERVICE_SIGN_OUT =
  'http://ibercivis-account.invalid/realms/citsci/protocol/openid-connect/logout?id_token_hint=x'

let sent
let assigned
let answer

beforeEach(() => {
  sent = []
  assigned = []
  answer = { status: 200, data: { detail: 'Successfully logged out.' } }

  api.defaults.adapter = async (config) => {
    sent.push(config)
    const response = { ...answer, statusText: '', headers: {}, config }
    if (response.status >= 400) {
      throw Object.assign(new Error(`answered ${response.status}`), { response })
    }
    return response
  }

  Object.defineProperty(window, 'location', {
    configurable: true,
    value: { origin: 'http://localhost:3020', assign: (url) => assigned.push(url) },
  })

  localStorage.setItem('token', 'the-api-token')
  localStorage.setItem('user', JSON.stringify({ pk: 1 }))
})

describe('signing out', () => {
  it('sends the API the token it is deleting', async () => {
    await authService.logout()

    expect(sent).toHaveLength(1)
    expect(sent[0].url).toBe('/api/auth/logout/')
    expect(sent[0].headers.Authorization).toBe('Token the-api-token')
  })

  it('sends an account that signed in with Ibercivis to end that session too', async () => {
    answer = { status: 200, data: { detail: 'Successfully logged out.', redirect_url: SERVICE_SIGN_OUT } }

    authService.logout()

    await vi.waitFor(() => expect(assigned).toEqual([SERVICE_SIGN_OUT]))
    expect(localStorage.getItem('token')).toBeNull()
    expect(localStorage.getItem('user')).toBeNull()
  })

  it('does not hand back to the caller while the page is leaving', async () => {
    answer = { status: 200, data: { redirect_url: SERVICE_SIGN_OUT } }
    let returned = false

    authService.logout().then(() => { returned = true })

    await vi.waitFor(() => expect(assigned).toHaveLength(1))
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(returned).toBe(false)
  })

  it('signs any other account out as before, going nowhere', async () => {
    await authService.logout()

    expect(assigned).toEqual([])
    expect(localStorage.getItem('token')).toBeNull()
    expect(localStorage.getItem('user')).toBeNull()
  })

  it('signs this browser out even when the API cannot be reached', async () => {
    answer = { status: 502, data: {} }

    await authService.logout()

    expect(assigned).toEqual([])
    expect(localStorage.getItem('token')).toBeNull()
  })
})
