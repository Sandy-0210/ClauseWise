import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vitest/config' // Vite's own config plus the `test` section (step 7.1)

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    // Lets us write `import { Button } from '@/components/ui/Button'`
    // instead of long relative paths like '../../../components/ui/Button'.
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    // Step 7.1: the browser calls /api/… on the page's own address and Vite passes it on to FastAPI. To the browser the
    // API is the same site, so the httpOnly refresh cookie (SameSite=Strict) is sent, and no CORS preflight is needed.
    // In production a reverse proxy does the same job (Phase 9).
    proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: false } },
  },
  preview: { proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: false } } },
  // Unit tests (step 7.1): `npm test`. Plain Node is enough for the API client; files next to the code as *.test.ts.
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
    // Step 8.1: `npm run test:coverage` — which lines of src/ the tests run (report in coverage/, not committed).
    coverage: { provider: 'v8', include: ['src/**/*.{ts,tsx}'], exclude: ['src/**/*.test.ts', 'src/**/*.d.ts'], reporter: ['text', 'json-summary'] },
  },
  build: {
    // Pages are code-split (src/lib/pageLoaders.ts). The main chunk is now mostly framework code
    // (react-dom, react-router, framer-motion) at ~540 kB raw / ~175 kB gzipped. The limit sits just
    // above that, so the warning still fires if a heavy library leaks into the main bundle again.
    chunkSizeWarningLimit: 600,
  },
})
