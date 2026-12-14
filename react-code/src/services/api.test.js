import { afterEach, beforeEach, describe, expect, it } from 'vitest'

/**
 * What the web app does when the API refuses its token. The API refuses a
 * token ten hours after the sign-in that created it (`tokens.py`), so this is
 * how a person whose token has expired gets back in: the app forgets the token
 * and sends them to the sign-in page. These go through the real `api` instance.
 */

import api from './api'

const realAdapter = api.defaults.adapter
const realLocation = Object.getOwnPropertyDescriptor(window, 'location')

let answer

afterEach(() => {
  api.defaults.adapter = realAdapter
  Object.defineProperty(window, 'location', realLocation)
})

beforeEach(() => {
  localStorage.clear()
  answer = { status: 200, data: {} }

  api.defaults.adapter = async (config) => {
    const response = { ...answer, statusText: '', headers: {}, config }
    if (response.status >= 400) {
      throw Object.assign(new Error(`answered ${response.status}`), { response })
    }
    return response
  }

  Object.defineProperty(window, 'location', {
    configurable: true,
    value: { origin: 'http://localhost:3020', href: 'http://localhost:3020/classify' },
  })
})

const signedIn = () => {
  localStorage.setItem('token', 'the-api-token')
  localStorage.setItem('user', JSON.stringify({ pk: 1 }))
}

describe('a request the API answers', () => {
  it('with 401 while signed in forgets the token and goes to the sign-in page', async () => {
    signedIn()
    answer = { status: 401, data: { detail: 'Invalid token.' } }

    await expect(api.get('/api/profiles/me/')).rejects.toThrow('answered 401')

    expect(localStorage.getItem('token')).toBeNull()
    expect(localStorage.getItem('user')).toBeNull()
    expect(window.location.href).toBe('/login')
  })

  it('with 401 while signed out stays on the page', async () => {
    answer = { status: 401, data: { detail: 'Authentication credentials were not provided.' } }

    await expect(api.get('/api/profiles/me/')).rejects.toThrow('answered 401')

    expect(window.location.href).toBe('http://localhost:3020/classify')
  })

  it('with 500 while signed in keeps the token and stays on the page', async () => {
    signedIn()
    answer = { status: 500, data: { detail: 'Server error.' } }

    await expect(api.get('/api/profiles/me/')).rejects.toThrow('answered 500')

    expect(localStorage.getItem('token')).toBe('the-api-token')
    expect(localStorage.getItem('user')).toBe(JSON.stringify({ pk: 1 }))
    expect(window.location.href).toBe('http://localhost:3020/classify')
  })

  it('with 403 for the legal terms while signed in keeps the token and stays on the page', async () => {
    signedIn()
    answer = { status: 403, data: { code: 'legal_acceptance_required' } }

    await expect(api.get('/api/profiles/me/')).rejects.toThrow('answered 403')

    expect(localStorage.getItem('token')).toBe('the-api-token')
    expect(localStorage.getItem('user')).toBe(JSON.stringify({ pk: 1 }))
    expect(window.location.href).toBe('http://localhost:3020/classify')
  })

  it('with 200 while signed in keeps the token', async () => {
    signedIn()

    await api.get('/api/profiles/me/')

    expect(localStorage.getItem('token')).toBe('the-api-token')
    expect(window.location.href).toBe('http://localhost:3020/classify')
  })
})
