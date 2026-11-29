import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${process.env.LESIONCAM_PORT ?? '5000'}`,
        changeOrigin: true,
      },
    },
  },
  test: { environment: 'jsdom', setupFiles: ['./tests/setup.js'] },
})
