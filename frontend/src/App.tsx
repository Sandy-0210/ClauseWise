import { lazy, type ReactNode } from 'react'
import { createBrowserRouter, Link, Navigate, RouterProvider } from 'react-router-dom'
import { AppLayout } from '@/components/layout/AppLayout'
import { Logo } from '@/components/layout/Logo'
import { RouteError } from '@/components/layout/RouteError'
import { Button } from '@/components/ui'
import { allNavItems } from '@/lib/navigation'
import { pageLoaders } from '@/lib/pageLoaders'
// Small, always-needed screens stay in the main bundle.
import { ComingSoonPage } from '@/pages/ComingSoonPage'
import { NotFoundPage } from '@/pages/NotFoundPage'

// Every real page is code-split: React.lazy renders it once its chunk has downloaded.
// While downloading, the nearest <Suspense> (in AppLayout) shows <PageFallback />.
const DashboardPage = lazy(pageLoaders['/dashboard'])
const ContractsPage = lazy(pageLoaders['/contracts'])
const ContractDetailsPage = lazy(pageLoaders['/contracts/:id'])
const UploadPage = lazy(pageLoaders['/upload'])
const DocumentsPage = lazy(pageLoaders['/documents'])
const AssistantPage = lazy(pageLoaders['/assistant'])
const RiskAnalysisPage = lazy(pageLoaders['/risk-analysis'])
const RemindersPage = lazy(pageLoaders['/reminders'])
const ReportsPage = lazy(pageLoaders['/reports'])
const ReportViewPage = lazy(pageLoaders['/reports/:reportId'])
const SettingsPage = lazy(pageLoaders['/settings'])
const UiKitPage = lazy(pageLoaders['/ui-kit'])

/** Temporary auth placeholder — replaced by the real Login/Registration pages next. */
function AuthPlaceholder({ title }: { title: string }) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center">
      <Logo />
      <h1 className="text-xl font-semibold">{title} page — coming next</h1>
      <Link to="/dashboard">
        <Button variant="outline">Go to dashboard</Button>
      </Link>
    </div>
  )
}

/** Pages that are built. Any nav item not listed here still shows the "being built" placeholder. */
const builtPages: Record<string, ReactNode> = {
  '/dashboard': <DashboardPage />,
  '/contracts': <ContractsPage />,
  '/upload': <UploadPage />,
  '/documents': <DocumentsPage />,
  '/assistant': <AssistantPage />,
  '/risk-analysis': <RiskAnalysisPage />,
  '/reminders': <RemindersPage />,
  '/reports': <ReportsPage />,
  '/settings': <SettingsPage />,
}


/**
 * Some pages need a URL parameter on the same route.
 * `:sessionId?` is OPTIONAL, so /assistant and /assistant/3 are ONE route → React keeps the same
 * AssistantPage mounted when the URL changes. (Two separate routes once unmounted the page mid-answer.)
 */
const routePathOverrides: Record<string, string> = {
  '/assistant': 'assistant/:sessionId?',
}

/**
 * Route table.
 * - Public routes (login/register) render without the sidebar.
 * - Everything under AppLayout gets sidebar + top bar.
 * Pages not built yet show a placeholder generated from the navigation config.
 */
const router = createBrowserRouter([
  { path: '/login', element: <AuthPlaceholder title="Login" /> },
  { path: '/register', element: <AuthPlaceholder title="Registration" /> },
  {
    path: '/',
    element: <AppLayout />,
    children: [
      {
        // A "pathless layout route": it adds no URL segment, only an error boundary, so a crash
        // or failed chunk shows RouteError INSIDE the app shell (sidebar and top bar stay usable).
        errorElement: <RouteError />,
        children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      ...allNavItems.map((item) => ({
        path: routePathOverrides[item.path] ?? item.path.slice(1),
        element: builtPages[item.path] ?? <ComingSoonPage item={item} />,
      })),
      // `:id` is a URL parameter: /contracts/101 matches with id = "101".
      { path: 'contracts/:id', element: <ContractDetailsPage /> },
      { path: 'reports/:reportId', element: <ReportViewPage /> },
      { path: 'ui-kit', element: <UiKitPage /> },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
])

export default function App() {
  return <RouterProvider router={router} />
}
