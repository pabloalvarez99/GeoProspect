import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  const isElectron = mode === 'electron'
  const isAndroid = mode === 'android'

  return {
    plugins: [react(), tailwindcss()],
    // Electron loads files from file:// and Capacitor Android uses relative paths
    base: (isElectron || isAndroid) ? './' : '/',
    server: {
      proxy: {
        '/api': 'http://localhost:8000',
      },
    },
    build: {
      rollupOptions: {
        output: {
          manualChunks: {
            // maplibre-gl is ~800 KB — isolate it so it's cached independently
            maplibre: ['maplibre-gl'],
            // React + router in one stable vendor chunk
            vendor: ['react', 'react-dom', 'react-router-dom'],
            // TanStack Query separate (changes less often)
            query: ['@tanstack/react-query'],
          },
        },
      },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: './src/__tests__/setup.js',
    },
  }
})
