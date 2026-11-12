import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { FileText, Mail, Plus, Search, Trash2, Upload } from 'lucide-react'
import {
  Avatar,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
  Input,
  Modal,
  PageHeader,
  RiskBadge,
  Select,
  Skeleton,
  Tabs,
  Textarea,
} from '@/components/ui'

const swatches = [
  ['bg-primary', 'Primary'],
  ['bg-success', 'Success / Low'],
  ['bg-warning', 'Warning / Medium'],
  ['bg-orange', 'High'],
  ['bg-danger', 'Danger / Critical'],
  ['bg-info', 'Info'],
  ['bg-surface-muted', 'Muted'],
  ['bg-fg', 'Foreground'],
]

/**
 * Living style guide: every reusable component in one place.
 * Lets us check the design in light and dark mode before building real pages.
 */
export function UiKitPage() {
  useEffect(() => {
    document.title = 'Design system · ClauseWise'
  }, [])
  const [tab, setTab] = useState('buttons')
  const [modalOpen, setModalOpen] = useState(false)
  const [email, setEmail] = useState('')
  const emailError = email && !/^\S+@\S+\.\S+$/.test(email) ? 'Enter a valid email address.' : undefined

  return (
    <>
      <PageHeader
        title="Design System"
        description="Reusable components used across ClauseWise. Toggle the theme in the top bar to check both modes."
        actions={<Badge variant="primary">Phase 1 · Foundation</Badge>}
      />

      <div className="grid gap-6">
        <Card>
          <CardHeader title="Colour tokens" description="Semantic colours — each adapts automatically to dark mode." />
          <CardContent className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {swatches.map(([cls, label]) => (
              <div key={label} className="flex items-center gap-3">
                <span className={`size-10 rounded-xl border border-border ${cls}`} />
                <span className="text-sm text-fg-muted">{label}</span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader title="Components" description="Interactive examples" />
          <div className="px-5 pt-3">
            <Tabs
              value={tab}
              onChange={setTab}
              tabs={[
                { value: 'buttons', label: 'Buttons' },
                { value: 'forms', label: 'Forms' },
                { value: 'badges', label: 'Badges', count: 9 },
                { value: 'feedback', label: 'Feedback' },
              ]}
            />
          </div>
          <CardContent>
            {tab === 'buttons' && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-2">
                  <Button leftIcon={<Plus className="size-4" />}>Primary</Button>
                  <Button variant="secondary">Secondary</Button>
                  <Button variant="outline" leftIcon={<Upload className="size-4" />}>Outline</Button>
                  <Button variant="ghost">Ghost</Button>
                  <Button variant="danger" leftIcon={<Trash2 className="size-4" />}>Danger</Button>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button size="sm">Small</Button>
                  <Button size="md">Medium</Button>
                  <Button size="lg">Large</Button>
                  <Button size="icon" variant="outline" aria-label="Search">
                    <Search className="size-4" />
                  </Button>
                  <Button loading>Saving</Button>
                  <Button disabled>Disabled</Button>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button variant="outline" onClick={() => setModalOpen(true)}>Open modal</Button>
                  <Button variant="outline" onClick={() => toast.success('Contract saved')}>Success toast</Button>
                  <Button variant="outline" onClick={() => toast.error('Upload failed: file is not a PDF')}>Error toast</Button>
                </div>
              </div>
            )}

            {tab === 'forms' && (
              <div className="grid max-w-2xl gap-4 sm:grid-cols-2">
                <Input
                  label="Email"
                  type="email"
                  placeholder="you@company.com"
                  leftIcon={<Mail />}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  error={emailError}
                  hint="Type an invalid email to see validation."
                />
                <Select
                  label="Contract type"
                  options={[
                    { value: 'rental', label: 'Rental / Lease' },
                    { value: 'nda', label: 'NDA' },
                    { value: 'employment', label: 'Employment' },
                    { value: 'service', label: 'Service / Vendor' },
                  ]}
                />
                <Input label="Counterparty" placeholder="e.g. CloudNine Pvt Ltd" />
                <Input label="Disabled" placeholder="Not editable" disabled />
                <div className="sm:col-span-2">
                  <Textarea label="Notes" placeholder="Anything to remember about this contract…" />
                </div>
              </div>
            )}

            {tab === 'badges' && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-2">
                  <RiskBadge level="low" />
                  <RiskBadge level="medium" />
                  <RiskBadge level="high" />
                  <RiskBadge level="critical" />
                </div>
                <div className="flex flex-wrap gap-2">
                  <Badge>Draft</Badge>
                  <Badge variant="primary">NDA</Badge>
                  <Badge variant="success" dot>Active</Badge>
                  <Badge variant="warning" dot>Expiring soon</Badge>
                  <Badge variant="info">Processing</Badge>
                </div>
                <div className="flex items-center gap-2">
                  <Avatar name="Priya Sharma" />
                  <Avatar name="Arjun Mehta" className="size-10" />
                </div>
              </div>
            )}

            {tab === 'feedback' && (
              <div className="grid gap-6 md:grid-cols-2">
                <div className="space-y-3">
                  <p className="text-sm font-medium">Loading skeleton</p>
                  <Skeleton className="h-5 w-2/3" />
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-5/6" />
                  <Skeleton className="h-24 w-full" />
                </div>
                <div className="rounded-xl border border-dashed border-border">
                  <EmptyState
                    icon={<FileText />}
                    title="No contracts yet"
                    description="Upload your first PDF to see AI-powered insights."
                    action={<Button size="sm" leftIcon={<Upload className="size-4" />}>Upload contract</Button>}
                  />
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Delete contract?"
        description="This removes the contract, its documents, and all AI analysis. This cannot be undone."
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button
              variant="danger"
              onClick={() => {
                setModalOpen(false)
                toast.success('Contract deleted (demo)')
              }}
            >
              Delete
            </Button>
          </>
        }
      />
    </>
  )
}
