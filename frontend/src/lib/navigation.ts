import {
  Bell,
  Bot,
  FileStack,
  FileText,
  LayoutDashboard,
  Settings,
  ShieldAlert,
  Upload,
  BarChart3,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  label: string
  path: string
  icon: LucideIcon
  description: string
  /** Small count bubble in the sidebar (mock for now). */
  badge?: number
}

export interface NavGroup {
  label: string
  items: NavItem[]
}

/**
 * Single source of truth for the sidebar AND the routes.
 * Adding a page = adding one entry here (plus its page component).
 */
export const navGroups: NavGroup[] = [
  {
    label: 'Overview',
    items: [
      { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard, description: 'Your contract portfolio at a glance.' },
    ],
  },
  {
    label: 'Contracts',
    items: [
      { label: 'All Contracts', path: '/contracts', icon: FileText, description: 'Search, filter, and manage every contract.' },
      { label: 'Documents', path: '/documents', icon: FileStack, description: 'Uploaded files and their processing status.' },
      { label: 'Upload', path: '/upload', icon: Upload, description: 'Add new contract PDFs for AI analysis.' },
    ],
  },
  {
    label: 'Intelligence',
    items: [
      { label: 'AI Assistant', path: '/assistant', icon: Bot, description: 'Ask questions about your contracts — answers cite pages.' },
      { label: 'Risk Analysis', path: '/risk-analysis', icon: ShieldAlert, description: 'Potential risks across your portfolio.' },
      { label: 'Reports', path: '/reports', icon: BarChart3, description: 'Generate and download contract intelligence reports.' },
    ],
  },
  {
    label: 'Manage',
    items: [
      { label: 'Reminders', path: '/reminders', icon: Bell, description: 'Deadlines, renewals, and payment dates.', badge: 3 },
      { label: 'Settings', path: '/settings', icon: Settings, description: 'Profile, appearance, security, and AI preferences.' },
    ],
  },
]

export const allNavItems = navGroups.flatMap((g) => g.items)
