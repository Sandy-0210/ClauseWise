import { useContext } from 'react'
import { ThemeContext } from '@/context/ThemeContext'

/** Read and change the theme from any component. */
export function useTheme() {
  const ctx = useContext(ThemeContext)
  if (!ctx) throw new Error('useTheme must be used inside <ThemeProvider>')
  return ctx
}
