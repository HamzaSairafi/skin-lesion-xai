import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

const root = fileURLToPath(new URL('../', import.meta.url))

export default defineConfig(({ mode }) => {
  const port = process.env.LESIONCAM_PORT ?? loadEnv(mode, root, 'LESIONCAM_PORT').LESIONCAM_PORT ?? '5000'
  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      strictPort: true,
      proxy: {
        '/api': {
          target: `http://127.0.0.1:${port}`,
          changeOrigin: true,
        },
      },
    },
    test: { environment: 'jsdom', setupFiles: ['./tests/setup.js'] },
  }
})
