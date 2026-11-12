import { useSearchParams } from 'react-router-dom'
import { Bell, Bot, KeyRound, Palette, ShieldAlert, User } from 'lucide-react'
import { PageHeader, Select } from '@/components/ui'
import { AccountSection } from '@/components/settings/AccountSection'
import { AiSection, AppearanceSection, NotificationsSection } from '@/components/settings/PreferenceSections'
import { ProfileSection } from '@/components/settings/ProfileSection'
import { SecuritySection } from '@/components/settings/SecuritySection'
import { cn } from '@/lib/utils'

const SECTIONS = [
  { id: 'profile', label: 'Profile', icon: User },
  { id: 'security', label: 'Password & security', icon: KeyRound },
  { id: 'appearance', label: 'Appearance', icon: Palette },
  { id: 'notifications', label: 'Notifications', icon: Bell },
  { id: 'ai', label: 'AI & privacy', icon: Bot },
  { id: 'account', label: 'Data & account', icon: ShieldAlert },
] as const

type SectionId = (typeof SECTIONS)[number]['id']

export function SettingsPage() {
  const [params, setParams] = useSearchParams()
  const section: SectionId = SECTIONS.find((s) => s.id === params.get('tab'))?.id ?? 'profile'
  const go = (id: SectionId) => setParams(id === 'profile' ? {} : { tab: id })

  return (
    <>
      <PageHeader title="Settings" description="Your profile, security, and how ClauseWise works for you." />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[14rem_minmax(0,1fr)]">
        {/* Phones/tablets: a dropdown. Desktop: a vertical list of sections. */}
        <div className="lg:hidden">
          <Select aria-label="Settings section" value={section} onChange={(e) => go(e.target.value as SectionId)} options={SECTIONS.map((s) => ({ value: s.id, label: s.label }))} />
        </div>
        <nav aria-label="Settings sections" className="hidden lg:block">
          <ul className="sticky top-24 space-y-0.5">
            {SECTIONS.map(({ id, label, icon: Icon }) => (
              <li key={id}>
                <button
                  onClick={() => go(id)}
                  aria-current={section === id ? 'page' : undefined}
                  className={cn(
                    'flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors',
                    section === id ? 'bg-primary-soft text-primary-soft-fg' : 'text-fg-muted hover:bg-surface-muted hover:text-fg',
                    id === 'account' && section !== id && 'text-danger-soft-fg/90 hover:text-danger-soft-fg',
                  )}
                >
                  <Icon className="size-4" aria-hidden /> {label}
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="min-w-0 max-w-3xl">
          {section === 'profile' && <ProfileSection />}
          {section === 'security' && <SecuritySection />}
          {section === 'appearance' && <AppearanceSection />}
          {section === 'notifications' && <NotificationsSection />}
          {section === 'ai' && <AiSection />}
          {section === 'account' && <AccountSection />}
        </div>
      </div>
    </>
  )
}
