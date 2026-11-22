import { useCallback, useEffect, useState } from 'react'
import { useDataVersion } from '@/hooks/useDataVersion'
import { getContractDetails, NotFoundError } from '@/services/contractDetails'
import type { ContractDetails } from '@/types'

type State =
  | { status: 'loading' }
  | { status: 'not_found' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: ContractDetails }

/**
 * Loads one contract's details.
 * The state is a "discriminated union": exactly one of loading / not_found / error / ready,
 * and TypeScript only lets you read `data` when status is "ready". No impossible combinations.
 */
export function useContractDetails(id: number) {
  const [result, setResult] = useState<{ key: string; state: State } | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  // Also reload when its documents or reminders change elsewhere (an upload finished, a reminder completed).
  const changes = useDataVersion(['documents', 'reminders'])
  const key = `${id}#${reloadKey}#${changes}`

  useEffect(() => {
    let ignore = false
    getContractDetails(id)
      .then((data) => !ignore && setResult({ key, state: { status: 'ready', data } }))
      .catch((e) => {
        if (ignore) return
        setResult({
          key,
          state: e instanceof NotFoundError ? { status: 'not_found' } : { status: 'error', message: e instanceof Error ? e.message : 'Something went wrong' },
        })
      })
    return () => {
      ignore = true
    }
  }, [id, key])

  // Loading is derived: the stored result belongs to a different request. On a reload we keep
  // showing the old data (no flash) — only a different contract id shows the loading state.
  const sameContract = result?.key.startsWith(`${id}#`)
  const state: State = !result || !sameContract ? { status: 'loading' } : result.state

  /** Update the data on screen without refetching (after a successful save). */
  const patch = useCallback((fn: (d: ContractDetails) => ContractDetails) => {
    setResult((r) => (r && r.state.status === 'ready' ? { ...r, state: { status: 'ready', data: fn(r.state.data) } } : r))
  }, [])

  const reload = useCallback(() => setReloadKey((k) => k + 1), [])

  return { state, patch, reload }
}
