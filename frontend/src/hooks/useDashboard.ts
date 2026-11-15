import { useCallback, useEffect, useState } from 'react'
import { useDataVersion } from '@/hooks/useDataVersion'
import { errorMessage } from '@/hooks/useAsync'
import { getDashboard, type DashboardData } from '@/services/dashboard'

/**
 * Loads dashboard data and tracks the three states every data screen has:
 * loading -> success (data) or error. Reloads by itself when contracts, reminders or risks change elsewhere.
 */
export function useDashboard() {
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [attempt, setAttempt] = useState(0)
  const changes = useDataVersion(['contracts', 'reminders', 'risks'])

  useEffect(() => {
    // `ignore` drops the answer if the user left the page (or a newer reload started) before it arrived.
    let ignore = false
    getDashboard()
      .then((d) => {
        if (ignore) return
        setData(d)
        setError(null)
      })
      .catch((e) => !ignore && setError(errorMessage(e, 'Could not load the dashboard.')))
      .finally(() => !ignore && setLoading(false))
    return () => {
      ignore = true
    }
  }, [attempt, changes])

  const reload = useCallback(() => {
    setLoading(true)
    setError(null)
    setAttempt((a) => a + 1)
  }, [])

  return { data, setData, loading, error, reload }
}
