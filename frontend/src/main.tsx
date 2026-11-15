import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Toaster } from 'react-hot-toast'
import { ThemeProvider } from '@/context/ThemeContext'
import App from './App.tsx'
import { restoreSession } from '@/services/auth'
import './index.css'

// Ask the API (with the httpOnly refresh cookie) whether we're still signed in BEFORE the first render, so a signed-in
// user never sees the login page flash. It takes one request; at most 10 s if the server hangs (services/api.ts).
await restoreSession()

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

// Development only: expose dev tools in the browser console (runRagEval, runA11y, simulateFailures).
// The dynamic import keeps it out of the production bundle entirely.
if (import.meta.env.DEV) {
  void import('./services/ragEval').then((m) => {
    ;(window as unknown as { runRagEval: typeof m.runRagEval }).runRagEval = m.runRagEval
  })
  // Fault injection: `simulateFailures(true)` makes every mock request fail (see services/mockApi.ts).
  void import('./services/mockApi').then((m) => {
    ;(window as unknown as { simulateFailures: (on: boolean) => void }).simulateFailures = (on) => {
      m.setSimulatedFailures(on)
      console.info(on ? 'Simulated failures ON — reload or navigate to see error states.' : 'Simulated failures OFF.')
    }
  })
  // Accessibility audit: run `await runA11y()` in the console on any page.
  void import('./dev/a11y').then((m) => {
    ;(window as unknown as { runA11y: typeof m.runA11y }).runA11y = m.runA11y
  })
}
