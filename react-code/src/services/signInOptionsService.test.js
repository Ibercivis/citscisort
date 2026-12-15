import { beforeEach, describe, expect, it, vi } from 'vitest'

const get = vi.fn()
vi.mock('axios', () => ({ default: { get: (...args) => get(...args) } }))

const service = async () => {
  vi.resetModules()
  return import('./signInOptionsService')
}

beforeEach(() => {
  get.mockReset()
})

describe('asking the API which ways in are open', () => {
  it('reads the answer', async () => {
    get.mockResolvedValue({ data: { ibercivis_account_only: true } })
    const { fetchIbercivisAccountOnly } = await service()

    expect(await fetchIbercivisAccountOnly()).toBe(true)
    expect(get.mock.calls[0][0]).toMatch(/\/api\/auth\/sign-in-options\/$/)
  })

  it('takes anything but true as no', async () => {
    get.mockResolvedValue({ data: {} })
    const { fetchIbercivisAccountOnly } = await service()

    expect(await fetchIbercivisAccountOnly()).toBe(false)
  })

  it('takes a failure as no', async () => {
    get.mockRejectedValue(new Error('Network Error'))
    const { fetchIbercivisAccountOnly } = await service()

    expect(await fetchIbercivisAccountOnly()).toBe(false)
  })

  it('asks once, however many pages want to know', async () => {
    get.mockResolvedValue({ data: { ibercivis_account_only: true } })
    const { fetchIbercivisAccountOnly } = await service()

    await fetchIbercivisAccountOnly()
    await fetchIbercivisAccountOnly()

    expect(get).toHaveBeenCalledTimes(1)
  })
})
