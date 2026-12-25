import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The browser's half of signing in with an Ibercivis account.
 *
 * What is worth asserting here is what the browser keeps and what it sends:
 * a PKCE challenge the service can check, a `state` it will not accept back
 * altered, and a `nonce` that reaches the API so the API can tie the ID token
 * to this one sign-in. The ID token itself is never seen here, which is the
 * point of the shape.
 */

const ISSUER = 'http://ibercivis-account.invalid/realms/citsci'
const CLIENT_ID = 'citscisort'
const AUTHORIZE = `${ISSUER}/protocol/openid-connect/auth`

vi.mock('./api', () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}))

let api
let service
let assigned
let requested

const loadService = async () => {
  vi.resetModules()
  api = (await import('./api')).default
  api.post.mockResolvedValue({ data: { key: 'the-api-token' } })
  api.get.mockResolvedValue({ data: { pk: 1, email: 'arrival@example.invalid' } })
  service = await import('./ibercivisAccountService')
}

beforeEach(async () => {
  vi.stubEnv('VITE_IBERCIVIS_ACCOUNT_ISSUER', ISSUER)
  vi.stubEnv('VITE_IBERCIVIS_ACCOUNT_CLIENT_ID', CLIENT_ID)

  assigned = []
  requested = []
  Object.defineProperty(window, 'location', {
    configurable: true,
    value: { origin: 'http://localhost:3020', assign: (url) => assigned.push(url) },
  })

  // `oauth4webapi` reads the discovery document off a real `Response`: it
  // checks the status and the content type before the JSON.
  globalThis.fetch = vi.fn(async (url) => {
    requested.push(String(url))
    return new Response(
      JSON.stringify({
        issuer: ISSUER,
        authorization_endpoint: AUTHORIZE,
        token_endpoint: `${ISSUER}/protocol/openid-connect/token`,
      }),
      { status: 200, headers: { 'content-type': 'application/json' } },
    )
  })

  await loadService()
})

const leaving = () => new URL(assigned.at(-1)).searchParams
const keptFor = (state) => JSON.parse(localStorage.getItem(`ibercivis-account-sign-in.${state}`))

describe('leaving for the Ibercivis sign-in service', () => {
  it('asks only for a code, never for a token in the browser', async () => {
    await service.startSignIn()

    expect(leaving().get('response_type')).toBe('code')
  })

  it('carries a PKCE challenge, hashed rather than sent in the clear', async () => {
    await service.startSignIn()

    const sent = leaving()
    const kept = keptFor(sent.get('state'))
    expect(sent.get('code_challenge_method')).toBe('S256')
    expect(sent.get('code_challenge')).not.toBe(kept.verifier)
    expect(sent.get('code_challenge')).toMatch(/^[\w-]{43}$/)
  })

  it('carries a state and a nonce, and keeps both for the way back', async () => {
    await service.startSignIn()

    const sent = leaving()
    const kept = keptFor(sent.get('state'))
    expect(sent.get('state')).toBe(kept.state)
    expect(sent.get('nonce')).toBe(kept.nonce)
    expect(kept.nonce.length).toBeGreaterThan(20)
  })

  it('asks for nothing about the person beyond who they are', async () => {
    await service.startSignIn()

    expect(leaving().get('scope')).toBe('openid email')
  })

  it('reads the service’s own endpoints instead of assembling them', async () => {
    await service.startSignIn()

    expect(requested).toContain(`${ISSUER}/.well-known/openid-configuration`)
    expect(assigned[0].startsWith(AUTHORIZE)).toBe(true)
  })

  it('sends the service this app’s own origin by default', async () => {
    await service.startSignIn()

    expect(leaving().get('redirect_uri')).toBe('http://localhost:3020/auth/ibercivis/callback')
  })

  it('can be told the callback page instead, for when the origin is not it', async () => {
    // The API redeems the code with its own copy of this address, so the two
    // have to agree. Served somewhere the API's FRONTEND_URL does not name,
    // the default is wrong and this is how it is made right.
    vi.resetModules()
    vi.stubEnv('VITE_IBERCIVIS_ACCOUNT_REDIRECT_URI', 'https://citscisort.example/auth/ibercivis/callback')
    const configured = await import('./ibercivisAccountService')

    await configured.startSignIn()

    expect(leaving().get('redirect_uri')).toBe('https://citscisort.example/auth/ibercivis/callback')
  })

  it('chooses a fresh verifier, state and nonce every time', async () => {
    await service.startSignIn()
    const first = keptFor(leaving().get('state'))
    await service.startSignIn()
    const second = keptFor(leaving().get('state'))

    expect(second.verifier).not.toBe(first.verifier)
    expect(second.state).not.toBe(first.state)
    expect(second.nonce).not.toBe(first.nonce)
  })
})

describe('coming back in another tab', () => {
  // A newly opened tab has an empty `sessionStorage`.
  const openTab = async () => {
    sessionStorage.clear()
    await loadService()
  }

  it('finishes the sign-in that the first tab started', async () => {
    await service.startSignIn()
    const sent = leaving()
    await openTab()

    await service.completeSignIn(`?code=a-code&state=${sent.get('state')}`)

    expect(api.post).toHaveBeenCalledWith(
      '/api/auth/ibercivis/',
      expect.objectContaining({ code: 'a-code', nonce: sent.get('nonce') }),
    )
  })

  it('still finishes when the first tab comes back before it', async () => {
    await service.startSignIn()
    const state = leaving().get('state')

    // The service sends the first tab back with this when another tab finishes.
    await expect(service.completeSignIn(
      `?error=temporarily_unavailable&error_description=authentication_expired&state=${state}`,
    )).rejects.toBeInstanceOf(service.CannotFinish)
    await openTab()
    await service.completeSignIn(`?code=a-code&state=${state}`)

    expect(localStorage.getItem('token')).toBe('the-api-token')
  })
})

describe('a sign-in that takes a long time', () => {
  afterEach(() => vi.useRealTimers())

  const startAndWait = async (hours) => {
    await service.startSignIn()
    vi.setSystemTime(Date.now() + hours * 60 * 60_000)
    return leaving().get('state')
  }

  it('finishes after the person leaves the password page open for hours', async () => {
    const state = await startAndWait(8)

    await service.completeSignIn(`?code=a-code&state=${state}`)

    expect(localStorage.getItem('token')).toBe('the-api-token')
  })

  it('does not finish after a day', async () => {
    const state = await startAndWait(25)

    await expect(service.completeSignIn(`?code=a-code&state=${state}`))
      .rejects.toBeInstanceOf(service.CannotFinish)
    expect(api.post).not.toHaveBeenCalled()
  })

  it('is deleted when the next one starts after a day', async () => {
    localStorage.setItem('user', '{}')
    const abandoned = await startAndWait(25)

    await service.startSignIn()

    expect(keptFor(abandoned)).toBeNull()
    expect(keptFor(leaving().get('state'))).not.toBeNull()
    expect(localStorage.getItem('user')).toBe('{}')
  })
})

describe('an entry that cannot be read', () => {
  it.each(['{not json', 'null', '{"startedAt":"not a time"}'])(
    'is deleted, and does not stop a new sign-in: %s',
    async (entry) => {
      localStorage.setItem('ibercivis-account-sign-in.damaged', entry)

      await service.startSignIn()
      await service.completeSignIn(`?code=a-code&state=${leaving().get('state')}`)

      expect(localStorage.getItem('ibercivis-account-sign-in.damaged')).toBeNull()
      expect(localStorage.getItem('token')).toBe('the-api-token')
    },
  )
})

describe('coming back with a code', () => {
  const start = async () => {
    await service.startSignIn()
    return keptFor(leaving().get('state'))
  }

  it('hands the code to this project’s API with the verifier and the nonce', async () => {
    const kept = await start()

    await service.completeSignIn(`?code=a-code&state=${kept.state}`)

    expect(api.post).toHaveBeenCalledWith('/api/auth/ibercivis/', {
      code: 'a-code',
      code_verifier: kept.verifier,
      nonce: kept.nonce,
    })
  })

  it('waits for acceptance before keeping a token or requesting the profile', async () => {
    const kept = await start()
    const offer = { link_ticket: 'one-use', email: 'arrival@example.invalid' }
    api.post.mockResolvedValueOnce({ data: offer, status: 202 })

    const pending = await service.completeSignIn(`?code=a-code&state=${kept.state}`)

    expect(pending).toEqual(offer)
    expect(localStorage.length).toBe(0)
    expect(api.get).not.toHaveBeenCalled()

    const { user } = await service.acceptLink(pending.link_ticket)
    expect(api.post).toHaveBeenLastCalledWith('/api/auth/ibercivis/link/', {
      link_ticket: 'one-use', accept: true,
    })
    expect(user.email).toBe(offer.email)
    expect(localStorage.getItem('token')).toBe('the-api-token')
  })

  it('keeps the token the API answers with', async () => {
    const kept = await start()

    await service.completeSignIn(`?code=a-code&state=${kept.state}`)

    expect(localStorage.getItem('token')).toBe('the-api-token')
  })

  it('refuses a state the service did not come back with', async () => {
    await start()

    await expect(
      service.completeSignIn('?code=a-code&state=someone-elses-state'),
    ).rejects.toThrow(/can no longer finish/)
    expect(api.post).not.toHaveBeenCalled()
  })

  it('refuses a code when this browser started no sign-in', async () => {
    await expect(
      service.completeSignIn('?code=a-code&state=whatever'),
    ).rejects.toThrow(/can no longer finish/)
    expect(api.post).not.toHaveBeenCalled()
  })

  it('reports what the service refused, rather than posting anything', async () => {
    const kept = await start()

    await expect(
      service.completeSignIn(
        `?error=access_denied&error_description=No+thanks&state=${kept.state}`,
      ),
    ).rejects.toThrow('No thanks')
    expect(api.post).not.toHaveBeenCalled()
  })

  it('reports an answer from another service as a failure, not as a used page', async () => {
    const kept = await start()
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})

    const failure = await service.completeSignIn(
      `?code=a-code&state=${kept.state}&iss=http://another-service.invalid`,
    ).catch((error) => error)

    expect(failure).not.toBeInstanceOf(service.CannotFinish)
    expect(failure.message).toMatch(/did not work/)
    expect(logged).toHaveBeenCalledWith(expect.any(String), expect.stringContaining('"iss"'))
    expect(api.post).not.toHaveBeenCalled()
  })

  it('does not repeat a refusal that came back without the state', async () => {
    // An `error_description` is text from elsewhere shown to the person, so it
    // is only worth repeating once the answer is known to be the one this
    // browser asked for. Anybody can open the callback page with a query
    // string of their own.
    await start()

    await expect(
      service.completeSignIn('?error=access_denied&error_description=Trust+me'),
    ).rejects.toThrow(/can no longer finish/)
    expect(api.post).not.toHaveBeenCalled()
  })

  it('spends the verifier once, whatever happened', async () => {
    const kept = await start()

    await service.completeSignIn(`?code=a-code&state=${kept.state}`)

    expect(keptFor(kept.state)).toBeNull()
  })

  it('carries on when the profile is still behind the legal step', async () => {
    const kept = await start()
    api.get.mockImplementation(async (url) => {
      if (url === '/api/profiles/me/') throw new Error('403')
      return { data: { pk: 1, email: 'arrival@example.invalid' } }
    })

    const { user } = await service.completeSignIn(`?code=a-code&state=${kept.state}`)

    expect(user.email).toBe('arrival@example.invalid')
  })
})

describe('when the service has not been configured', () => {
  beforeEach(async () => {
    vi.resetModules()
    vi.stubEnv('VITE_IBERCIVIS_ACCOUNT_ISSUER', '')
    vi.stubEnv('VITE_IBERCIVIS_ACCOUNT_CLIENT_ID', '')
    service = await import('./ibercivisAccountService')
  })

  it('says so rather than offering a way in that cannot work', () => {
    expect(service.isConfigured()).toBe(false)
  })

  it('refuses to start a sign-in', async () => {
    await expect(service.startSignIn()).rejects.toThrow(/not configured/)
  })
})
