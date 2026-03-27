import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // Proxy all /api/* requests to Flask backend
      '/api': {
        target: 'http://localhost:10000',
        changeOrigin: true,
      },
      // Proxy upload route
      '/upload': {
        target: 'http://localhost:10000',
        changeOrigin: true,
      },
    },
  },
})
