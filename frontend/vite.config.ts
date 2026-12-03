import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const back = process.env.BACKEND_PORT || '8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.FRONTEND_PORT || 5173),
    strictPort: true,
    proxy: {
      '/api': { target: `http://127.0.0.1:${back}`, rewrite: (p) => p.replace(/^\/api/, '') },
    },
  },
})
