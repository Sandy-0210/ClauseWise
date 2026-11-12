import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    // Lets us write `import { Button } from '@/components/ui/Button'`
    // instead of long relative paths like '../../../components/ui/Button'.
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: { port: 5173 },
  build: {
    // Pages are code-split (src/lib/pageLoaders.ts). The main chunk is now mostly framework code
    // (react-dom, react-router, framer-motion) at ~540 kB raw / ~175 kB gzipped. The limit sits just
    // above that, so the warning still fires if a heavy library leaks into the main bundle again.
    chunkSizeWarningLimit: 600,
  },
})
