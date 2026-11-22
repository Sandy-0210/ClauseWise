/**
 * Code splitting — one loader per page.
 *
 * `import('…')` (with parentheses) is a *dynamic* import. Vite sees it at build time and puts that
 * page — plus anything only it uses, like Recharts for the Dashboard — into its own file ("chunk").
 * The browser downloads a chunk the first time the page is visited, instead of downloading every
 * page up front.
 *
 * The same functions are used for:
 *   1. React.lazy(...) in App.tsx — load when the route renders, and
 *   2. preloadPage(...) — load early when the user hovers a sidebar link, so the click feels instant.
 * Calling import() twice is fine: the browser caches the module after the first call.
 */
export const pageLoaders = {
  '/dashboard': () => import('@/pages/DashboardPage').then((m) => ({ default: m.DashboardPage })),
  '/contracts': () => import('@/pages/ContractsPage').then((m) => ({ default: m.ContractsPage })),
  '/contracts/compare': () => import('@/pages/ComparePage').then((m) => ({ default: m.ComparePage })),
  '/contracts/:id': () => import('@/pages/ContractDetailsPage').then((m) => ({ default: m.ContractDetailsPage })),
  '/search': () => import('@/pages/SearchPage').then((m) => ({ default: m.SearchPage })),
  '/upload': () => import('@/pages/UploadPage').then((m) => ({ default: m.UploadPage })),
  '/documents': () => import('@/pages/DocumentsPage').then((m) => ({ default: m.DocumentsPage })),
  '/assistant': () => import('@/pages/AssistantPage').then((m) => ({ default: m.AssistantPage })),
  '/risk-analysis': () => import('@/pages/RiskAnalysisPage').then((m) => ({ default: m.RiskAnalysisPage })),
  '/reminders': () => import('@/pages/RemindersPage').then((m) => ({ default: m.RemindersPage })),
  '/reports': () => import('@/pages/ReportsPage').then((m) => ({ default: m.ReportsPage })),
  '/reports/:reportId': () => import('@/pages/ReportViewPage').then((m) => ({ default: m.ReportViewPage })),
  '/settings': () => import('@/pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
  '/login': () => import('@/pages/LoginPage').then((m) => ({ default: m.LoginPage })),
  '/register': () => import('@/pages/RegisterPage').then((m) => ({ default: m.RegisterPage })),
  '/ui-kit': () => import('@/pages/UiKitPage').then((m) => ({ default: m.UiKitPage })),
} as const

export type PagePath = keyof typeof pageLoaders

/** Start downloading a page's code without showing it (no-op for pages that aren't split). */
export function preloadPage(path: string) {
  const load = pageLoaders[path as PagePath]
  if (load) void load().catch(() => {}) // a failed preload is harmless; the real navigation will retry
}
