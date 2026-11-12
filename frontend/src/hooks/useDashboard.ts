import { useCallback, useEffect, useState } from 'react'
import { getDashboard, type DashboardData } from '@/services/dashboard'

/**
 * Loads dashboard data and tracks the three states every data screen has:
 * loading -> success (data) or error.
 */
export function useDashboard() {
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setData(await getDashboard())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the dashboard.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // `ignore` guards against setting state after the component has unmounted
    // (e.g. the user navigates away before the request finishes).
    let ignore = false
    getDashboard()
      .then((d) => !ignore && setData(d))
      .catch((e) => !ignore && setError(e instanceof Error ? e.message : 'Could not load the dashboard.'))
      .finally(() => !ignore && setLoading(false))
    return () => {
      ignore = true
    }
  }, [])

  return { data, setData, loading, error, reload: load }
}
