import { useEffect, useState } from 'react'
import { useDataVersion } from '@/hooks/useDataVersion'
import type { DataTopic } from '@/services/changes'

/**
 * Step 7.3 — a value from the API that stays current: loaded once, loaded again when one of `topics` changes, and
 * every `everyMs` (a deadline becomes "due this week" just by time passing, without anything changing).
 * Until the first answer arrives — or if it fails — `initial` is used: the badge shows nothing rather than an error.
 */
export function useLive<T>(load: () => Promise<T>, topics: readonly DataTopic[], initial: T, everyMs = 5 * 60_000): T {
  const [value, setValue] = useState<T>(initial)
  const [tick, setTick] = useState(0)
  const changes = useDataVersion(topics)

  useEffect(() => {
    const timer = setInterval(() => setTick((t) => t + 1), everyMs)
    return () => clearInterval(timer)
  }, [everyMs])

  useEffect(() => {
    let ignore = false
    load()
      .then((v) => !ignore && setValue(v))
      .catch(() => {
        /* keep the last value: a badge is not worth an error message */
      })
    return () => {
      ignore = true
    }
    // `load` is a stable module function; reload on data changes and on the timer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [changes, tick])

  return value
}
