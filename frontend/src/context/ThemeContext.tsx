import { createContext, useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { MotionConfig } from 'framer-motion'

export type ThemePreference = 'light' | 'dark' | 'system'
export type ResolvedTheme = 'light' | 'dark'

interface ThemeContextValue {
  /** What the user picked (may be "system"). */
  theme: ThemePreference
  /** What is actually shown right now. */
  resolvedTheme: ResolvedTheme
  setTheme: (theme: ThemePreference) => void
  toggleTheme: () => void
  /** "Reduce animations" preference (accessibility): turns off motion app-wide. */
  reduceMotion: boolean
  setReduceMotion: (on: boolean) => void
}

const STORAGE_KEY = 'clausewise-theme'
const MOTION_KEY = 'clausewise-reduce-motion'
const darkQuery = '(prefers-color-scheme: dark)'

// oxlint-disable-next-line react/only-export-components -- context object is shared with the useTheme hook
export const ThemeContext = createContext<ThemeContextValue | null>(null)

function readStoredTheme(): ThemePreference {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    if (value === 'light' || value === 'dark' || value === 'system') return value
  } catch {
    // localStorage can be blocked (private mode) — fall back to system.
  }
  return 'system'
}

function systemTheme(): ResolvedTheme {
  return window.matchMedia(darkQuery).matches ? 'dark' : 'light'
}

/**
 * Provides the current theme to the whole app and keeps the `dark` class on <html> in sync.
 * Any component can read it with the `useTheme()` hook.
 */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemePreference>(readStoredTheme)
  const [system, setSystem] = useState<ResolvedTheme>(systemTheme)
  const [reduceMotion, setReduceMotionState] = useState(() => {
    try {
      return localStorage.getItem(MOTION_KEY) === '1'
    } catch {
      return false
    }
  })

  // Follow OS changes while the preference is "system".
  useEffect(() => {
    const media = window.matchMedia(darkQuery)
    const onChange = () => setSystem(media.matches ? 'dark' : 'light')
    media.addEventListener('change', onChange)
    return () => media.removeEventListener('change', onChange)
  }, [])

  const resolvedTheme: ResolvedTheme = theme === 'system' ? system : theme

  useEffect(() => {
    document.documentElement.classList.toggle('dark', resolvedTheme === 'dark')
  }, [resolvedTheme])

  const setTheme = useCallback((next: ThemePreference) => {
    setThemeState(next)
    try {
      localStorage.setItem(STORAGE_KEY, next)
    } catch {
      /* ignore */
    }
  }, [])

  const setReduceMotion = useCallback((on: boolean) => {
    setReduceMotionState(on)
    try {
      localStorage.setItem(MOTION_KEY, on ? '1' : '0')
    } catch {
      /* ignore */
    }
  }, [])

  const toggleTheme = useCallback(() => {
    setTheme(resolvedTheme === 'dark' ? 'light' : 'dark')
  }, [resolvedTheme, setTheme])

  const value = useMemo(
    () => ({ theme, resolvedTheme, setTheme, toggleTheme, reduceMotion, setReduceMotion }),
    [theme, resolvedTheme, setTheme, toggleTheme, reduceMotion, setReduceMotion],
  )

  // MotionConfig: 'user' follows the OS "reduce motion" setting; 'always' turns animations off for everyone.
  // A CSS class also stops Tailwind transitions/animations (spinners keep spinning — they show progress).
  useEffect(() => {
    document.documentElement.classList.toggle('reduce-motion', reduceMotion)
  }, [reduceMotion])

  return (
    <ThemeContext.Provider value={value}>
      <MotionConfig reducedMotion={reduceMotion ? 'always' : 'user'}>{children}</MotionConfig>
    </ThemeContext.Provider>
  )
}
