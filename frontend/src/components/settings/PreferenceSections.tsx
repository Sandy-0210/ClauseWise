import type { ReactNode } from 'react'
import toast from 'react-hot-toast'
import { Info, Lock, Monitor, Moon, Sun } from 'lucide-react'
import { Card, CardContent, CardHeader, LoadError, Select, Skeleton, Switch } from '@/components/ui'
import { useAsync } from '@/hooks/useAsync'
import { useTheme } from '@/hooks/useTheme'
import { cn } from '@/lib/utils'
import { getSettings, updateSettings } from '@/services/settings'

/** A group of radio "cards" — bigger click targets than tiny radio buttons. */
function RadioCards<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: T; title: string; hint: string; icon?: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <div>
      <p className="mb-2 text-sm font-medium" id={`rc-${label}`}>{label}</p>
      <div role="radiogroup" aria-labelledby={`rc-${label}`} className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={value === o.value}
            onClick={() => onChange(o.value)}
            className={cn('cursor-pointer rounded-xl border p-3 text-left transition-colors', value === o.value ? 'border-primary bg-primary-soft/50' : 'border-border hover:bg-surface-muted')}
          >
            <span className="flex items-center gap-2 text-sm font-medium">
              {o.icon}
              {o.title}
            </span>
            <span className="mt-0.5 block text-xs text-fg-muted">{o.hint}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

export function AppearanceSection() {
  const { theme, setTheme, reduceMotion, setReduceMotion } = useTheme()
  return (
    <Card>
      <CardHeader title="Appearance" description="Saved in this browser and applied immediately." />
      <CardContent className="space-y-6">
        <RadioCards
          label="Theme"
          value={theme}
          onChange={setTheme}
          options={[
            { value: 'light', title: 'Light', hint: 'Bright and clear', icon: <Sun className="size-4" aria-hidden /> },
            { value: 'dark', title: 'Dark', hint: 'Easier on the eyes at night', icon: <Moon className="size-4" aria-hidden /> },
            { value: 'system', title: 'System', hint: 'Match your device', icon: <Monitor className="size-4" aria-hidden /> },
          ]}
        />
        <div className="border-t border-border pt-5">
          <Switch
            label="Reduce animations"
            description="Turns off page fades, sliding panels and other motion. Your device's “reduce motion” setting is always respected too."
            checked={reduceMotion}
            onChange={setReduceMotion}
          />
        </div>
      </CardContent>
    </Card>
  )
}

/**
 * Loads the stored settings once and saves each change immediately ("auto-save") with an
 * optimistic update: the switch flips at once, and flips back if saving fails.
 */
function useSettings() {
  const { data: settings, setData: setSettings, error, retry } = useAsync(getSettings)

  const save = async (patch: Parameters<typeof updateSettings>[0]) => {
    const previous = settings
    setSettings((s) => s && { notifications: { ...s.notifications, ...patch.notifications }, ai: { ...s.ai, ...patch.ai } })
    try {
      setSettings(await updateSettings(patch))
      toast.success('Saved', { id: 'settings-saved' }) // same id → repeated saves replace one toast instead of stacking
    } catch {
      setSettings(previous)
      toast.error('Could not save that setting.')
    }
  }
  return { settings, save, error, retry }
}

export function NotificationsSection() {
  const { settings, save, error, retry } = useSettings()
  if (!settings && error) return <LoadError title="Couldn't load your notification settings" message={error} onRetry={retry} />
  if (!settings) return <Skeleton className="h-72 rounded-2xl" />
  const n = settings.notifications
  return (
    <Card>
      <CardHeader title="Notifications" description="Changes save automatically." />
      <CardContent className="space-y-5">
        <Switch label="In-app alerts" description="The red badge on Reminders and the bell in the top bar." checked={n.inAppAlerts} onChange={(v) => save({ notifications: { inAppAlerts: v } })} />
        <div className="space-y-5 border-t border-border pt-5">
          <Switch label="Email me before deadlines" description="Renewal notices, expiry dates and payments." checked={n.emailReminders} onChange={(v) => save({ notifications: { emailReminders: v } })} />
          <div className={cn('max-w-xs', !n.emailReminders && 'opacity-60')}>
            <Select
              label="Send the email"
              disabled={!n.emailReminders}
              value={String(n.remindDaysBefore)}
              onChange={(e) => save({ notifications: { remindDaysBefore: Number(e.target.value) as 1 | 3 | 7 | 14 } })}
              options={[
                { value: '1', label: '1 day before' },
                { value: '3', label: '3 days before' },
                { value: '7', label: '1 week before' },
                { value: '14', label: '2 weeks before' },
              ]}
            />
          </div>
          <Switch label="Weekly digest" description="Monday morning summary of what's coming up." checked={n.weeklyDigest} onChange={(v) => save({ notifications: { weeklyDigest: v } })} />
        </div>
        <p className="flex gap-2 rounded-lg bg-surface-muted px-3 py-2.5 text-xs text-fg-muted">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden /> Your choices are saved now; emails start once the backend's email service is set up (a later phase).
        </p>
      </CardContent>
    </Card>
  )
}

export function AiSection() {
  const { settings, save, error, retry } = useSettings()
  if (!settings && error) return <LoadError title="Couldn't load your AI settings" message={error} onRetry={retry} />
  if (!settings) return <Skeleton className="h-96 rounded-2xl" />
  const a = settings.ai
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="AI assistant" description="How explanations and answers are written for you." />
        <CardContent className="space-y-6">
          <RadioCards
            label="Explanation style"
            value={a.explanationStyle}
            onChange={(v) => save({ ai: { explanationStyle: v } })}
            options={[
              { value: 'simple', title: 'Simple', hint: 'Everyday words, no jargon' },
              { value: 'standard', title: 'Standard', hint: 'Plain English with key terms' },
              { value: 'legal', title: 'Legal terms', hint: 'Keeps the legal vocabulary' },
            ]}
          />
          <RadioCards
            label="Answer length"
            value={a.answerLength}
            onChange={(v) => save({ ai: { answerLength: v } })}
            options={[
              { value: 'concise', title: 'Concise', hint: 'Short and to the point' },
              { value: 'detailed', title: 'Detailed', hint: 'More context and examples' },
            ]}
          />
          <div className="max-w-xs">
            <Select
              label="New chats search"
              value={a.defaultScope}
              onChange={(e) => save({ ai: { defaultScope: e.target.value as 'all' | 'ask' } })}
              options={[
                { value: 'all', label: 'All my contracts' },
                { value: 'ask', label: 'Ask me each time' },
              ]}
            />
          </div>
          {/* Shown, but locked on — a deliberate product decision. */}
          <div className="border-t border-border pt-5">
            <Switch label="Show sources with every answer" description="Always on: every answer must point to the page it came from, so you can check it." checked onChange={() => {}} disabled />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="flex gap-3 text-sm">
          <Lock className="mt-0.5 size-4 shrink-0 text-fg-subtle" aria-hidden />
          <div className="text-fg-muted">
            <p className="font-medium text-fg">How your documents are used</p>
            <p className="mt-1">
              To answer questions, relevant passages of your contracts are sent to the AI model your administrator configured (Gemini, OpenAI, or a local Ollama
              model that never leaves your machine). ClauseWise sends only what's needed to answer you and doesn't use your documents to train anything; how a
              cloud provider handles requests is set by that provider's data policy. Search indexes (embeddings) are built on our own server.
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
