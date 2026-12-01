import '@testing-library/jest-dom/vitest'
import { afterEach, vi } from 'vitest'
import { cleanup } from '@testing-library/react'

afterEach(() => {
  cleanup()
  // `restoreAllMocks` puts a spy back; from Vitest 4 it no longer empties a
  // `vi.fn()`'s call history, so a mock shared by a module mock carries its
  // calls into the next test unless this is here. Every test that asserts
  // something was *not* called needs it.
  vi.resetAllMocks()
  vi.restoreAllMocks()
  localStorage.clear()
  sessionStorage.clear()
})
