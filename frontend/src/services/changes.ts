/**
 * Step 7.1 (decision D11) — "this kind of data changed, load it again".
 *
 * Phase 1 had one in-memory database, so every page saw a change at once. With a real API each page has its own copy
 * of what it loaded. When a service CHANGES something (completes a reminder, uploads a file…) it calls
 * `emitChange('reminders')`; every screen showing reminders (the page, the sidebar badge, the dashboard) reloads.
 *
 * Topics are coarse on purpose: reloading a little more than needed is cheap; showing stale data is a bug.
 */
export type DataTopic = 'contracts' | 'documents' | 'reminders' | 'risks' | 'reports' | 'chats' | 'user' | 'settings' | 'notifications'

type Listener = (topics: ReadonlySet<DataTopic>) => void

const listeners = new Set<Listener>()
const versions = new Map<DataTopic, number>()

/** Many contract changes also change what other screens show (an upload adds a contract, a document AND reminders). */
const ALSO: Partial<Record<DataTopic, DataTopic[]>> = {
  contracts: ['risks', 'reminders', 'notifications'], // archiving / deleting a contract changes the risk list and reminders too
  documents: ['contracts', 'risks', 'reminders', 'notifications'], // an upload's analysis creates all of these
  reminders: ['notifications'], // the bell shows reminders that are due
}

export function emitChange(...topics: DataTopic[]) {
  const all = new Set<DataTopic>()
  for (const t of topics) {
    all.add(t)
    ALSO[t]?.forEach((x) => all.add(x))
  }
  for (const t of all) versions.set(t, (versions.get(t) ?? 0) + 1)
  listeners.forEach((listener) => listener(all))
}

/** Subscribe to changes of any of `topics`. Returns an unsubscribe function. */
export function onChange(topics: readonly DataTopic[], listener: () => void): () => void {
  const wrapped: Listener = (changed) => {
    if (topics.some((t) => changed.has(t))) listener()
  }
  listeners.add(wrapped)
  return () => listeners.delete(wrapped)
}

/** A number that goes up whenever one of `topics` changes: put it in a hook's dependency list to reload. */
export function changeVersion(topics: readonly DataTopic[]): number {
  return topics.reduce((sum, t) => sum + (versions.get(t) ?? 0), 0)
}
