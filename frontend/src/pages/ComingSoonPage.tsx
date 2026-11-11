import { Link } from 'react-router-dom'
import { Hammer } from 'lucide-react'
import { Button, Card, EmptyState, PageHeader } from '@/components/ui'
import type { NavItem } from '@/lib/navigation'

/** Temporary placeholder so every sidebar link works while we build pages one by one. */
export function ComingSoonPage({ item }: { item: NavItem }) {
  return (
    <>
      <PageHeader title={item.label} description={item.description} />
      <Card>
        <EmptyState
          icon={<Hammer />}
          title="This page is being built"
          description={`The ${item.label} page is next in the Phase 1 build order. The layout, navigation, and theme around it are ready.`}
          action={
            <Link to="/ui-kit">
              <Button variant="outline">View design system</Button>
            </Link>
          }
        />
      </Card>
    </>
  )
}
