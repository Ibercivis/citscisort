import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// The test runner, kept out of `vite.config.js` so that nothing the tests
// need can change what `npm run build` produces.
export default defineConfig({
  plugins: [react()],
  define: {
    __APP_VERSION__: JSON.stringify('test'),
    __APP_COMMIT__: JSON.stringify('test'),
    __APP_BUILD_DATE__: JSON.stringify('2026-01-01'),
  },
  test: {
    environment: 'happy-dom',
    // From Node 25, Node defines a `localStorage` of its own, which hides
    // happy-dom's and leaves it undefined in every test. Node 24 accepts the
    // flag as well, so one config serves both.
    execArgv: ['--no-experimental-webstorage'],
    globals: true,
    setupFiles: ['./src/test/setup.js'],
    include: ['src/**/*.test.{js,jsx}'],
  },
})
