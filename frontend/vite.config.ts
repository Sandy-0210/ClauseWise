import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vitest/config' // Vite's own config plus the `test` section (step 7.1)

// ./dev.sh sets API_PORT when another program already uses 8000.
const apiTarget = `http://localhost:${process.env.API_PORT ?? '8000'}`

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
    proxy: { '/api': { target: apiTarget, changeOrigin: false } },
  },
  preview: { proxy: { '/api': { target: apiTarget, changeOrigin: false } } },
  // `npm test` runs two groups, files next to the code:
  //   unit (step 7.1)  *.test.ts   plain Node — enough for the services and the API client;
  //   ui   (step 8.4)  *.test.tsx  React components in jsdom, a fake browser page made of JavaScript (no real browser).
  test: {
    projects: [
      { extends: true, test: { name: 'unit', environment: 'node', include: ['src/**/*.test.ts'] } },
      { extends: true, test: { name: 'ui', environment: 'jsdom', include: ['src/**/*.test.tsx'], setupFiles: ['src/test/setup.ts'] } },
    ],
    // Step 8.1: `npm run test:coverage` — which lines of src/ the tests run (report in coverage/, not committed).
    coverage: { provider: 'v8', include: ['src/**/*.{ts,tsx}'], exclude: ['src/**/*.test.{ts,tsx}', 'src/test/**', 'src/**/*.d.ts'], reporter: ['text', 'json-summary'] },
  },
  build: {
    // Pages are code-split (src/lib/pageLoaders.ts). The main chunk is now mostly framework code
    // (react-dom, react-router, framer-motion) at ~540 kB raw / ~175 kB gzipped. The limit sits just
    // above that, so the warning still fires if a heavy library leaks into the main bundle again.
    chunkSizeWarningLimit: 600,
  },
})
