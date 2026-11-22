import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeftRight, Columns2 } from 'lucide-react'
import { Badge, Button, Card, EmptyState, PageHeader, Skeleton, Switch } from '@/components/ui'
import { useAsync } from '@/hooks/useAsync'
import { cn } from '@/lib/utils'
import { compareContracts } from '@/services/contracts'

/**
 * Step 7.5 — compare two contracts: /contracts/compare?a=12&b=15 (from the Contracts page: select two, "Compare").
 * The table comes from the API ready-made; differences are highlighted and can be shown alone.
 */
export function ComparePage() {
  const [params, setParams] = useSearchParams()
  const a = Number(params.get('a'))
  const b = Number(params.get('b'))
  const valid = Number.isInteger(a) && Number.isInteger(b) && a > 0 && b > 0 && a !== b
  const [onlyDifferences, setOnlyDifferences] = useState(false)
  const { data, error, retry } = useAsync(() => (valid ? compareContracts(a, b) : Promise.reject(new Error('Choose two different contracts to compare.'))), [a, b])

  useEffect(() => {
    document.title = 'Compare contracts · ClauseWise'
  }, [])

  const swap = () => setParams({ a: String(b), b: String(a) })
  const rows = data ? data.rows.filter((r) => !onlyDifferences || !r.same) : []

  return (
    <>
      <PageHeader
        title="Compare contracts"
        description="Two contracts side by side: dates, money, notice, renewal, the kinds of clauses and the risks found."
        actions={
          <Link to="/contracts">
            <Button variant="outline">Back to contracts</Button>
          </Link>
        }
      />

      {error && !data ? (
        <Card>
          <EmptyState
            icon={<Columns2 />}
            title="Can't compare these"
            description={error}
            action={
              valid ? (
                <Button variant="outline" onClick={retry}>Try again</Button>
              ) : (
                <Link to="/contracts">
                  <Button variant="outline">Choose two contracts</Button>
                </Link>
              )
            }
          />
        </Card>
      ) : !data ? (
        <Skeleton className="h-96 rounded-2xl" aria-busy="true" aria-label="Loading comparison" />
      ) : (
        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-center gap-3 border-b border-border px-5 py-3">
            <Badge variant={data.differences.length ? 'warning' : 'success'}>
              {data.differences.length ? `${data.differences.length} difference${data.differences.length === 1 ? '' : 's'}` : 'No differences'}
            </Badge>
            <div className="ml-auto">
              <Switch checked={onlyDifferences} onChange={setOnlyDifferences} label="Only differences" />
            </div>
            <Button size="sm" variant="ghost" leftIcon={<ArrowLeftRight className="size-3.5" />} onClick={swap}>
              Swap sides
            </Button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <caption className="sr-only">Comparison of {data.a.title} and {data.b.title}</caption>
              <thead>
                <tr className="border-b border-border text-left text-xs text-fg-muted">
                  <th scope="col" className="w-48 px-5 py-3 font-medium">Aspect</th>
                  <th scope="col" className="px-3 py-3 font-medium">
                    <Link to={`/contracts/${data.a.id}`} className="text-fg hover:text-primary hover:underline">{data.a.title}</Link>
                  </th>
                  <th scope="col" className="px-3 py-3 font-medium">
                    <Link to={`/contracts/${data.b.id}`} className="text-fg hover:text-primary hover:underline">{data.b.title}</Link>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((r) => (
                  <tr key={r.aspect} className={cn(!r.same && 'bg-warning-soft/70')}>
                    {/* A coloured edge as well as the tint: the difference must show in both themes and without colour vision. */}
                    <th scope="row" className={cn('border-l-4 px-5 py-3 text-left align-top font-medium', r.same ? 'border-transparent text-fg-muted' : 'border-warning text-fg')}>
                      {r.aspect}
                      {!r.same && <span className="sr-only"> (different)</span>}
                    </th>
                    <td className="px-3 py-3 align-top whitespace-pre-line">{r.a}</td>
                    <td className="px-3 py-3 align-top whitespace-pre-line">{r.b}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  )
}
