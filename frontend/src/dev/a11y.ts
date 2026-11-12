import axe from 'axe-core'

/**
 * Development-only accessibility audit, run from the browser console:  await runA11y()
 *
 * axe-core is the engine behind most accessibility checkers (browser DevTools, Lighthouse).
 * It inspects the live page for WCAG 2.1 A/AA problems: colour contrast, missing labels,
 * invalid ARIA, duplicate ids, buttons without names, and more.
 * Automated tools find roughly a third to a half of real problems — keyboard and screen-reader
 * testing by a person is still needed (Phase 8).
 */
export async function runA11y(context: axe.ElementContext = document) {
  const result = await axe.run(context, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    resultTypes: ['violations'],
  })
  const rows = result.violations.flatMap((v) =>
    v.nodes.map((n) => ({ rule: v.id, impact: v.impact, help: v.help, target: n.target.join(' '), detail: n.failureSummary?.split('\n')[1]?.trim() ?? '' })),
  )
  console.table(rows)
  console.info(`axe: ${result.violations.length} rule(s) violated, ${rows.length} element(s) affected`)
  return { violations: result.violations.length, rows }
}
