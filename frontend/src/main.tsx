import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Toaster } from 'react-hot-toast'
import { ThemeProvider } from '@/context/ThemeContext'
import App from './App.tsx'
import './index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <App />
      {/* Toast container — styled with our tokens so it matches light & dark mode. */}
      <Toaster
        position="bottom-right"
        toastOptions={{
          className: '!bg-surface !text-fg !border !border-border !shadow-pop !rounded-xl !text-sm',
          success: { iconTheme: { primary: 'var(--success)', secondary: '#fff' } },
          error: { iconTheme: { primary: 'var(--danger)', secondary: '#fff' } },
        }}
      />
    </ThemeProvider>
  </StrictMode>,
)
