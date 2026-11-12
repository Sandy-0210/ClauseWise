import { useCallback, useEffect, useState, type DependencyList } from 'react'

/** Turns any thrown value into a sentence we can show the user. */
export function errorMessage(e: unknown, fallback = 'Something went wrong. Please try again.'): string {
  return e instanceof Error && e.message ? e.message : fallback
}

/**
 * Loads data for a screen and tracks the three states every data screen has:
 * loading (data null, no error) -> success (data) or failure (error).
 *
 * - `retry()` runs the request again (used by the "Try again" button and for background refreshes).
 * - `setData` lets a page update the list optimistically after a user action.
 * - If a background refresh fails while data is already showing, the old data stays on screen
 *   (pages show the error state only when there is nothing else to show).
 */
export function useAsync<T>(load: () => Promise<T>, deps: DependencyList = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    // `ignore` drops the answer if the page changed or unmounted before the request finished.
    let ignore = false
    load()
      .then((d) => {
        if (ignore) return
        setData(d)
        setError(null)
      })
      .catch((e) => !ignore && setError(errorMessage(e)))
    return () => {
      ignore = true
    }
    // `load` is usually an inline function, so the caller's `deps` decide when to re-run.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, attempt])

  const retry = useCallback(() => {
    setError(null)
    setAttempt((a) => a + 1)
  }, [])

  return { data, setData, error, retry }
}
