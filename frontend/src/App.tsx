import { lazy, type ReactNode } from 'react'
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom'
import { PublicOnly, RequireAuth } from '@/components/auth/RouteGuards'
import { AppLayout } from '@/components/layout/AppLayout'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { RouteError } from '@/components/layout/RouteError'
import { allNavItems } from '@/lib/navigation'
import { pageLoaders } from '@/lib/pageLoaders'
// Small, always-needed screens stay in the main bundle.
import { NotFoundPage } from '@/pages/NotFoundPage'

// Every real page is code-split: React.lazy renders it once its chunk has downloaded.
// While downloading, the nearest <Suspense> (in AppLayout) shows <PageFallback />.
const DashboardPage = lazy(pageLoaders['/dashboard'])
const ContractsPage = lazy(pageLoaders['/contracts'])
const ContractDetailsPage = lazy(pageLoaders['/contracts/:id'])
const ComparePage = lazy(pageLoaders['/contracts/compare'])
const SearchPage = lazy(pageLoaders['/search'])
const UploadPage = lazy(pageLoaders['/upload'])
const DocumentsPage = lazy(pageLoaders['/documents'])
const AssistantPage = lazy(pageLoaders['/assistant'])
const RiskAnalysisPage = lazy(pageLoaders['/risk-analysis'])
const RemindersPage = lazy(pageLoaders['/reminders'])
const ReportsPage = lazy(pageLoaders['/reports'])
const ReportViewPage = lazy(pageLoaders['/reports/:reportId'])
const SettingsPage = lazy(pageLoaders['/settings'])
const UiKitPage = lazy(pageLoaders['/ui-kit'])
const LoginPage = lazy(pageLoaders['/login'])
const RegisterPage = lazy(pageLoaders['/register'])

/** The page for each sidebar item. (Every Phase 1 page is built, so the old "coming soon" placeholder is gone.) */
const navPages: Record<string, ReactNode> = {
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
 * - Public routes (login/register) use AuthLayout and redirect signed-in users into the app.
 * - Everything under AppLayout needs a session (RequireAuth) and gets the sidebar + top bar.
 * Pages not built yet show a placeholder generated from the navigation config.
 */
const router = createBrowserRouter([
  // Public pages: no sidebar; a signed-in user is redirected into the app.
  {
    element: (
      <PublicOnly>
        <AuthLayout />
      </PublicOnly>
    ),
    errorElement: <RouteError />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
    ],
  },
  // Everything else needs a session.
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      {
        // A "pathless layout route": it adds no URL segment, only an error boundary, so a crash
        // or failed chunk shows RouteError INSIDE the app shell (sidebar and top bar stay usable).
        errorElement: <RouteError />,
        children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      ...allNavItems.map((item) => ({
        path: routePathOverrides[item.path] ?? item.path.slice(1),
        element: navPages[item.path] ?? <NotFoundPage />,
      })),
      // `:id` is a URL parameter: /contracts/101 matches with id = "101".
      { path: 'contracts/compare', element: <ComparePage /> },
      { path: 'search', element: <SearchPage /> },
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
