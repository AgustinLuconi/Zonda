import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { configDefaults } from 'vitest/config'
import { defineConfig } from 'vite'

const API_PROXY = {
  '/api': 'http://localhost:8000',
  '/health': 'http://localhost:8000',
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: API_PROXY },
  // "vite preview" también reenvía la API (lo usan las pruebas con navegador).
  preview: { proxy: API_PROXY },
  test: {
    environment: 'jsdom',
    // Las pruebas con navegador (e2e/) las corre Playwright, no Vitest.
    exclude: [...configDefaults.exclude, 'e2e/**'],
  },
})
