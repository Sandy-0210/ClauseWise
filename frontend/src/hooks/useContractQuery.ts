import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { ContractQuery, SortField, SortOrder, StatusTab } from '@/services/contracts'
import type { ContractType, RiskLevel } from '@/types'

const STATUS: StatusTab[] = ['all', 'active', 'expiring_soon', 'expired', 'archived']
const TYPES: (ContractType | 'all')[] = ['all', 'nda', 'rental', 'employment', 'service', 'freelance', 'loan', 'partnership', 'other']
const RISKS: (RiskLevel | 'all')[] = ['all', 'low', 'medium', 'high', 'critical']
const SORTS: SortField[] = ['createdAt', 'title', 'expiryDate', 'riskScore', 'contractValue']

/** Only accept values from a known list — the URL is user input and can contain anything. */
function oneOf<T extends string>(value: string | null, allowed: readonly T[], fallback: T): T {
  return allowed.includes(value as T) ? (value as T) : fallback
}

/**
 * The Contracts page keeps ALL its filters in the URL, e.g.
 *   /contracts?q=lease&status=active&type=rental&risk=high&sort=expiryDate&order=asc&page=2
 * Benefits: Back/Forward work, a filtered view can be bookmarked or shared,
 * and other pages can link straight into a filter (the Dashboard does).
 */
export function useContractQuery() {
  const [params, setParams] = useSearchParams()

  const query: Required<Omit<ContractQuery, 'pageSize'>> = useMemo(
    () => ({
      search: params.get('q') ?? '',
      // The Dashboard links to ?status=expiring_soon, which is one of our tabs.
      status: oneOf(params.get('status'), STATUS, 'all'),
      contractType: oneOf(params.get('type'), TYPES, 'all'),
      riskLevel: oneOf(params.get('risk'), RISKS, 'all'),
      favoritesOnly: params.get('fav') === '1',
      sortBy: oneOf(params.get('sort'), SORTS, 'createdAt'),
      order: oneOf<SortOrder>(params.get('order'), ['asc', 'desc'], 'desc'),
      page: Math.max(1, Number(params.get('page')) || 1),
    }),
    [params],
  )

  /** Change some filters. Any change other than the page number sends you back to page 1. */
  const update = useCallback(
    (changes: Partial<typeof query>) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          const set = (key: string, value: string, defaultValue: string) =>
            value === defaultValue ? next.delete(key) : next.set(key, value) // keep URLs short
          if (changes.search !== undefined) set('q', changes.search.trim(), '')
          if (changes.status !== undefined) set('status', changes.status, 'all')
          if (changes.contractType !== undefined) set('type', changes.contractType, 'all')
          if (changes.riskLevel !== undefined) set('risk', changes.riskLevel, 'all')
          if (changes.favoritesOnly !== undefined) set('fav', changes.favoritesOnly ? '1' : '0', '0')
          if (changes.sortBy !== undefined) set('sort', changes.sortBy, 'createdAt')
          if (changes.order !== undefined) set('order', changes.order, 'desc')
          set('page', String(changes.page ?? 1), '1')
          return next
        },
        // Typing in search shouldn't create a history entry per keystroke.
        { replace: changes.search !== undefined },
      )
    },
    [setParams],
  )

  const clearFilters = useCallback(() => setParams({}), [setParams])

  const hasFilters =
    query.search !== '' || query.contractType !== 'all' || query.riskLevel !== 'all' || query.favoritesOnly || query.status !== 'all'

  return { query, update, clearFilters, hasFilters }
}
