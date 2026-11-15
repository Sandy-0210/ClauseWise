import { useCallback, useSyncExternalStore } from 'react'
import { changeVersion, onChange, type DataTopic } from '@/services/changes'

/**
 * Step 7.1 — reload when data changes elsewhere in the app:
 *
 *   const version = useDataVersion(['reminders'])
 *   const { data } = useAsync(() => listReminders(filters), [filters, version])
 *
 * useSyncExternalStore is React's way to read a value that lives outside React (here: the change counters).
 */
export function useDataVersion(topics: readonly DataTopic[]): number {
  const key = topics.join(',') // a new array on every render must not re-subscribe
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const subscribe = useCallback((notify: () => void) => onChange(topics, notify), [key])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const read = useCallback(() => changeVersion(topics), [key])
  return useSyncExternalStore(subscribe, read)
}
