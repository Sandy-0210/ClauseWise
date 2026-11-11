import type { ReactNode } from 'react'
import { createBrowserRouter, Link, Navigate, RouterProvider } from 'react-router-dom'
import { FileText } from 'lucide-react'
import { AppLayout } from '@/components/layout/AppLayout'
import { Logo } from '@/components/layout/Logo'
import { Button } from '@/components/ui'
import { allNavItems, type NavItem } from '@/lib/navigation'
import { ComingSoonPage } from '@/pages/ComingSoonPage'
import { ContractsPage } from '@/pages/ContractsPage'
import { DashboardPage } from '@/pages/DashboardPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { UiKitPage } from '@/pages/UiKitPage'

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
}

const contractDetailsPlaceholder: NavItem = {
  label: 'Contract Details',
  path: '/contracts/:id',
  icon: FileText,
  description: 'Summary, clauses, risks, and key dates for one contract.',
}

/**
 * Route table.
 * - Public routes (login/register) render without the sidebar.
 * - Everything under AppLayout gets sidebar + top bar.
 * In this foundation step every app page is a placeholder generated from the navigation config.
 */
const router = createBrowserRouter([
  { path: '/login', element: <AuthPlaceholder title="Login" /> },
  { path: '/register', element: <AuthPlaceholder title="Registration" /> },
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      ...allNavItems.map((item) => ({
        path: item.path.slice(1),
        element: builtPages[item.path] ?? <ComingSoonPage item={item} />,
      })),
      // `:id` is a URL parameter: /contracts/101 matches with id = "101".
      { path: 'contracts/:id', element: <ComingSoonPage item={contractDetailsPlaceholder} /> },
      { path: 'ui-kit', element: <UiKitPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
])

export default function App() {
  return <RouterProvider router={router} />
}
