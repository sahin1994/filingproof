import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  // While working on the screens, `npm run dev` passes the calls on to `filingproof serve`.
  server: { host: '127.0.0.1', port: 5173, proxy: { '/api': 'http://localhost:8000' } },
  test: {
    environment: 'jsdom',
    setupFiles: './src/testing/setup.ts',
    // Newer versions of Node have their own localStorage, which hides the one in jsdom.
    execArgv: ['--no-experimental-webstorage'],
  },
})
