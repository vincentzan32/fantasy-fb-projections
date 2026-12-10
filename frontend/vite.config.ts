import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In dev (and `vite preview`), /api/* is proxied to the local FastAPI server so no CORS
// setup is needed. API_PROXY_TARGET lets the Advisor e2e run use its own API on :8001.
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: { '/api': { target: apiTarget, rewrite: (p) => p.replace(/^\/api/, '') } },
  },
})
