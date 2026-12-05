import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // Dev proxy: /api/* → http://localhost:8000/* (override with
      // RESOLVEIQ_API_URL when port 8000 is taken by another project).
      '/api': {
        target: process.env.RESOLVEIQ_API_URL || 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})