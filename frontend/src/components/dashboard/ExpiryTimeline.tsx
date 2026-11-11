import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

interface MonthPoint {
  month: string
  label: string
  count: number
  titles: string[]
}

/** Custom hover card: Recharts passes `active` and `payload` (the hovered month's data). */
function ExpiryTooltip({ active, payload }: { active?: boolean; payload?: { payload: MonthPoint }[] }) {
  const point = payload?.[0]?.payload
  if (!active || !point) return null
  const [year, month] = point.month.split('-')
  const heading = new Date(Number(year), Number(month) - 1, 1).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })
  return (
    <div className="max-w-64 rounded-xl border border-border bg-surface px-3 py-2.5 text-xs shadow-pop">
      <p className="font-semibold text-fg">{heading}</p>
      <p className="mt-0.5 text-fg-muted">
        {point.count === 0 ? 'No contracts expire' : `${point.count} contract${point.count === 1 ? '' : 's'} expire${point.count === 1 ? 's' : ''}`}
      </p>
      {point.titles.length > 0 && (
        <ul className="mt-1.5 space-y-0.5 text-fg">
          {point.titles.map((t) => (
            <li key={t} className="truncate">• {t}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * Column chart of contracts expiring in each of the next 12 months (Recharts).
 * - ResponsiveContainer makes the SVG resize with its card.
 * - Colours come from our CSS variables, so the chart follows light/dark theme automatically.
 */
export function ExpiryTimeline({ data }: { data: MonthPoint[] }) {
  return (
    <>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 16, right: 4, bottom: 0, left: -24 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: 'var(--fg-subtle)', fontSize: 12 }} interval="preserveStartEnd" minTickGap={8} tickMargin={8} />
            {/* ^ On narrow screens Recharts skips month labels that would overlap. */}
            <YAxis allowDecimals={false} domain={[0, (max: number) => Math.max(max, 2)]} tickLine={false} axisLine={false} tick={{ fill: 'var(--fg-subtle)', fontSize: 12 }} width={48} />
            <Tooltip content={<ExpiryTooltip />} cursor={{ fill: 'var(--surface-muted)' }} />
            <Bar dataKey="count" fill="var(--primary)" radius={[4, 4, 0, 0]} maxBarSize={24}>
              {/* Value on the cap — only for months that have expiries (no "0" clutter). */}
              <LabelList dataKey="count" position="top" fill="var(--fg-muted)" fontSize={12} formatter={(v: unknown) => (v ? String(v) : '')} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {/* Screen-reader table view of the same numbers. */}
      <table className="sr-only">
        <caption>Contracts expiring per month</caption>
        <tbody>
          {data.map((d) => (
            <tr key={d.month}>
              <th scope="row">{d.month}</th>
              <td>{d.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
