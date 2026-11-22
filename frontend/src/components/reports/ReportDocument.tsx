import type { ReactNode } from 'react'
import { Logo } from '@/components/layout/Logo'
import { RiskBadge } from '@/components/ui'
import { contractTypeLabels, formatCompactINR, formatDate } from '@/lib/format'
import { clauseTypeLabels, frequencyLabels, reviewStatusLabels, riskCategoryLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import type { ContractReportContent, PortfolioReportContent, Report } from '@/types'

const inr = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`

/** A report section. `break-inside-avoid` keeps short blocks from splitting across printed pages. */
function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-8 first:mt-0">
      <h2 className="mb-3 border-b border-border pb-2 text-sm font-semibold tracking-wider text-fg-muted uppercase print:break-after-avoid">{title}</h2>
      {children}
    </section>
  )
}

/** "p. 4" in a report = page of the ORIGINAL contract PDF, so a reader can check the source. */
const Page = ({ n }: { n: number }) => <span className="font-mono text-[11px] whitespace-nowrap text-fg-subtle">p. {n}</span>

function ContractBody({ c }: { c: ContractReportContent }) {
  const has = (s: ContractReportContent['sections'][number]) => c.sections.includes(s)
  const openRisks = c.risks.filter((r) => r.reviewStatus === 'open')
  return (
    <>
      <dl className="mb-8 grid grid-cols-2 gap-x-6 gap-y-3 rounded-xl bg-surface-muted p-4 text-sm sm:grid-cols-4 print:bg-transparent print:p-0">
        {[
          ['Type', contractTypeLabels[c.contract.contractType]],
          ['Other party', c.contract.counterparty ?? '—'],
          ['Value', c.contract.contractValue !== null ? formatCompactINR(c.contract.contractValue) : '—'],
          ['Risk score', c.contract.riskScore !== null ? `${c.contract.riskScore} / 100` : '—'],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="text-xs text-fg-subtle">{k}</dt>
            <dd className="font-medium text-fg">{v}</dd>
          </div>
        ))}
      </dl>

      {has('summary') && (
        <Section title="Summary">
          <p className="leading-relaxed">{c.executiveSummary}</p>
          {c.detailedSummary.length > 0 && (
            <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-fg-muted">
              {c.detailedSummary.map((p) => <li key={p}>{p}</li>)}
            </ul>
          )}
        </Section>
      )}

      {has('key_terms') && c.keyTerms.length > 0 && (
        <Section title="Key terms">
          <table className="w-full text-sm">
            <tbody className="divide-y divide-border">
              {c.keyTerms.map((t) => (
                <tr key={t.label} className="break-inside-avoid">
                  <th scope="row" className="w-44 py-2 pr-4 text-left font-normal text-fg-muted">{t.label}</th>
                  <td className="py-2 font-medium">
                    {t.value}
                    {t.verified && <span className="ml-2 text-xs font-normal text-success-soft-fg">✓ verified</span>}
                  </td>
                  <td className="py-2 text-right"><Page n={t.page} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      )}

      {has('risks') && (
        <Section title={`Potential risks (${openRisks.length} open)`}>
          {c.risks.length === 0 ? (
            <p className="text-sm text-fg-muted">No significant risks were flagged.</p>
          ) : (
            <ol className="space-y-4">
              {c.risks.map((r) => (
                <li key={r.title} className="break-inside-avoid">
                  <div className="flex flex-wrap items-center gap-2">
                    <RiskBadge level={r.severity} short />
                    <span className="text-xs text-fg-subtle">{riskCategoryLabels[r.category]}</span>
                    {r.reviewStatus !== 'open' && <span className="text-xs text-fg-subtle">· {reviewStatusLabels[r.reviewStatus]}</span>}
                    <span className="ml-auto"><Page n={r.page} /></span>
                  </div>
                  <p className="mt-1 font-medium">{r.title}</p>
                  <p className="mt-0.5 text-sm text-fg-muted">{r.explanation}</p>
                  {r.recommendation && <p className="mt-1 text-sm"><span className="font-medium">Suggestion: </span><span className="text-fg-muted">{r.recommendation}</span></p>}
                </li>
              ))}
            </ol>
          )}
        </Section>
      )}

      {has('clauses') && c.clauses.length > 0 && (
        <Section title="Key clauses in plain English">
          <ol className="space-y-3">
            {c.clauses.map((cl) => (
              <li key={cl.title} className="break-inside-avoid">
                <p className="flex items-baseline gap-2">
                  <span className="font-medium">{cl.title}</span>
                  <span className="text-xs text-fg-subtle">{clauseTypeLabels[cl.clauseType]}{cl.importance === 'high' && ' · important'}</span>
                  <span className="ml-auto"><Page n={cl.page} /></span>
                </p>
                <p className="mt-0.5 text-sm text-fg-muted">
                  {cl.plainEnglish ?? 'No plain-English explanation yet.'}
                  {/* On paper there's no button to check it, so the report says who wrote it (step 6.7's hand review). */}
                  {cl.plainEnglish && cl.plainEnglishSource === 'ai' && <span className="ml-1 text-xs text-fg-subtle">(AI-written: check against p. {cl.page})</span>}
                </p>
              </li>
            ))}
          </ol>
        </Section>
      )}

      {has('payments_dates') && (c.payments.length > 0 || c.dates.length > 0) && (
        <Section title="Payments and key dates">
          {c.payments.length > 0 && (
            <table className="mb-4 w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-fg-subtle">
                  <th className="pb-1 font-medium">Payment</th>
                  <th className="pb-1 font-medium">How often</th>
                  <th className="pb-1 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {c.payments.map((p) => (
                  <tr key={p.description} className="break-inside-avoid">
                    <td className="py-2 pr-3">{p.description}<span className="block text-xs text-fg-subtle">{[p.dueRule, `p. ${p.page}`].filter(Boolean).join(' · ')}</span></td>
                    <td className="py-2 pr-3 text-fg-muted">{frequencyLabels[p.frequency]}</td>
                    <td className="py-2 text-right font-medium tabular-nums">{inr(p.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <ul className="divide-y divide-border text-sm">
            {c.dates.map((d) => (
              <li key={`${d.label}-${d.date}`} className="flex justify-between gap-4 py-2">
                <span className="text-fg-muted">{d.label}</span>
                <span className="font-medium tabular-nums">{formatDate(d.date)}</span>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
  )
}

function PortfolioBody({ p }: { p: PortfolioReportContent }) {
  const t = p.totals
  return (
    <>
      <dl className="mb-8 grid grid-cols-2 gap-4 sm:grid-cols-3">
        {[
          ['Contracts in force', String(t.contracts)],
          ['Total value', formatCompactINR(t.portfolioValue)],
          ['Open risks', String(t.openRisks)],
          ['Expiring in 30 days', String(t.expiringIn30Days)],
          ['Overdue reminders', String(t.overdueReminders)],
          ['Active', String(t.active)],
        ].map(([k, v]) => (
          <div key={k} className="rounded-xl border border-border p-3 break-inside-avoid">
            <dt className="text-xs text-fg-subtle">{k}</dt>
            <dd className="mt-0.5 text-xl font-semibold">{v}</dd>
          </div>
        ))}
      </dl>

      <Section title="Risk overview">
        <table className="w-full text-sm">
          <tbody className="divide-y divide-border">
            {p.riskDistribution.map((r) => (
              <tr key={r.level}>
                <td className="py-2"><RiskBadge level={r.level} short /></td>
                <td className="py-2 text-right font-medium tabular-nums">{r.count} contract{r.count === 1 ? '' : 's'}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {p.riskiest.length > 0 && (
          <>
            <p className="mt-5 mb-2 text-sm font-medium">Highest risk scores</p>
            <ol className="list-decimal space-y-1 pl-5 text-sm">
              {p.riskiest.map((c) => (
                <li key={c.title}>
                  {c.title} — <span className="font-medium">{c.riskScore}</span> <span className="text-fg-muted">({c.openRisks} open risk{c.openRisks === 1 ? '' : 's'})</span>
                </li>
              ))}
            </ol>
          </>
        )}
      </Section>

      <Section title="Contracts by type">
        <ul className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
          {p.byType.map((b) => (
            <li key={b.type} className="flex justify-between gap-3"><span className="text-fg-muted">{contractTypeLabels[b.type]}</span><span className="font-medium">{b.count}</span></li>
          ))}
        </ul>
      </Section>

      <Section title="Expiring in the next 90 days">
        {p.expiring.length === 0 ? (
          <p className="text-sm text-fg-muted">Nothing expires in the next 90 days.</p>
        ) : (
          <ul className="divide-y divide-border text-sm">
            {p.expiring.map((e) => (
              <li key={e.title} className="flex justify-between gap-4 py-2">
                <span>{e.title}{e.autoRenewal && <span className="ml-2 text-xs text-warning-soft-fg">auto-renews</span>}</span>
                <span className="font-medium whitespace-nowrap tabular-nums">{formatDate(e.expiryDate)}</span>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Deadlines in the next 30 days">
        {p.upcoming.length === 0 ? (
          <p className="text-sm text-fg-muted">No upcoming deadlines.</p>
        ) : (
          <ul className="divide-y divide-border text-sm">
            {p.upcoming.map((u) => (
              <li key={`${u.title}-${u.dueDate}`} className="flex justify-between gap-4 py-2">
                <span>{u.title}{u.contractTitle && <span className="block text-xs text-fg-subtle">{u.contractTitle}</span>}</span>
                <span className="font-medium whitespace-nowrap tabular-nums">{formatDate(u.dueDate)}</span>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  )
}

/**
 * The report as a "document". On screen it's a paper-like card; when printed (Save as PDF),
 * the app shell is hidden and the card's border/shadow/padding are removed (print: utilities).
 */
export function ReportDocument({ report, className }: { report: Report; className?: string }) {
  const user = useCurrentUser()
  return (
    <article className={cn('mx-auto max-w-3xl rounded-2xl border border-border bg-surface p-6 text-fg shadow-card sm:p-10 print:max-w-none print:rounded-none print:border-0 print:p-0 print:shadow-none', className)}>
      <header className="mb-8 flex items-start justify-between gap-4 border-b border-border pb-6">
        <div>
          <p className="text-xs font-semibold tracking-wider text-primary uppercase">{report.kind === 'contract' ? 'Contract intelligence report' : 'Portfolio summary'}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">{report.content.kind === 'contract' ? report.content.contract.title : 'Your contract portfolio'}</h1>
          <p className="mt-1 text-sm text-fg-muted">
            Generated {new Date(report.generatedAt).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' })} · {user.organization}
          </p>
        </div>
        {/* Hidden on phones (it squeezed the title); always shown on paper. */}
        <Logo className="hidden shrink-0 sm:flex print:flex" />
      </header>

      {report.content.kind === 'contract' ? <ContractBody c={report.content} /> : <PortfolioBody p={report.content} />}

      <footer className="mt-10 border-t border-border pt-4 text-xs leading-relaxed text-fg-subtle">
        This report was produced with AI assistance from the uploaded documents and reflects them as of the generation date. It is preliminary
        information, not legal advice. Page numbers refer to the original contract PDF.
      </footer>
    </article>
  )
}
