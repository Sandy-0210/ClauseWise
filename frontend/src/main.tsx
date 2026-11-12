import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Toaster } from 'react-hot-toast'
import { ThemeProvider } from '@/context/ThemeContext'
import App from './App.tsx'
import { restoreSession } from '@/services/auth'
import './index.css'

// Restore a saved sign-in BEFORE the first render, so a signed-in user never sees the login page flash.
restoreSession()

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

// Development only: expose the RAG evaluation in the browser console as runRagEval().
// The dynamic import keeps it out of the production bundle entirely.
if (import.meta.env.DEV) {
  void import('./services/ragEval').then((m) => {
    ;(window as unknown as { runRagEval: typeof m.runRagEval }).runRagEval = m.runRagEval
  })
}
