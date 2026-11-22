import { useState, type FormEvent } from 'react'
import toast from 'react-hot-toast'
import { Check, Eye, EyeOff, Laptop, Smartphone, X } from 'lucide-react'
import { Badge, Button, Card, CardContent, CardHeader, Input, Skeleton } from '@/components/ui'
import { errorMessage, useAsync } from '@/hooks/useAsync'
import { formatRelativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { changePassword, listLoginSessions, passwordProblems, signOutOtherSessions, signOutSession, ValidationError } from '@/services/settings'

/** Show/hide button inside a password field. aria-pressed tells screen readers its state. */
function Reveal({ shown, onToggle }: { shown: boolean; onToggle: () => void }) {
  return (
    <button type="button" onClick={onToggle} aria-pressed={shown} aria-label={shown ? 'Hide password' : 'Show password'} className="cursor-pointer rounded-md p-1.5 text-fg-subtle hover:text-fg">
      {shown ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
    </button>
  )
}

const RULES = [
  { label: 'At least 8 characters', test: (p: string) => p.length >= 8 },
  { label: 'Contains a letter', test: (p: string) => /[A-Za-z]/.test(p) },
  { label: 'Contains a number', test: (p: string) => /\d/.test(p) },
]

export function SecuritySection() {
  const [form, setForm] = useState({ current: '', next: '', confirm: '' })
  const [show, setShow] = useState({ current: false, next: false })
  const [errors, setErrors] = useState<Partial<Record<'current' | 'next' | 'confirm', string>>>({})
  const [saving, setSaving] = useState(false)
  const { data: sessions, setData: setSessions, error: sessionsError, retry } = useAsync(listLoginSessions)
  const [signingOut, setSigningOut] = useState(false)
  const [endingId, setEndingId] = useState<number | null>(null)

  const set = (k: keyof typeof form, v: string) => {
    setForm((f) => ({ ...f, [k]: v }))
    setErrors((e) => ({ ...e, [k]: undefined }))
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const errs: typeof errors = {}
    if (!form.current) errs.current = 'Enter your current password.'
    const problems = passwordProblems(form.next)
    if (problems.length) errs.next = `Needs ${problems.join(', ')}.`
    if (form.confirm !== form.next) errs.confirm = "Passwords don't match."
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    try {
      const others = await changePassword(form.current, form.next)
      setForm({ current: '', next: '', confirm: '' }) // never keep passwords in memory longer than needed
      // For safety the API signs out every OTHER device when the password changes.
      toast.success(others ? `Password changed. ${others} other device${others === 1 ? ' was' : 's were'} signed out.` : 'Password changed')
      if (others) retry()
    } catch (err) {
      if (err instanceof ValidationError) setErrors({ [err.field]: err.message })
      else toast.error(errorMessage(err, 'Could not change your password.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Change password" />
        <CardContent>
          <form onSubmit={submit} noValidate className="max-w-md space-y-4">
            <Input
              label="Current password"
              type={show.current ? 'text' : 'password'}
              value={form.current}
              onChange={(e) => set('current', e.target.value)}
              error={errors.current}
              autoComplete="current-password"
              rightSlot={<Reveal shown={show.current} onToggle={() => setShow((s) => ({ ...s, current: !s.current }))} />}
            />
            <div>
              <Input
                label="New password"
                type={show.next ? 'text' : 'password'}
                value={form.next}
                onChange={(e) => set('next', e.target.value)}
                error={errors.next}
                autoComplete="new-password"
                rightSlot={<Reveal shown={show.next} onToggle={() => setShow((s) => ({ ...s, next: !s.next }))} />}
              />
              {/* Live checklist so you know the rules before submitting. */}
              <ul className="mt-2 space-y-1" aria-label="Password requirements">
                {RULES.map((r) => {
                  const ok = r.test(form.next)
                  return (
                    <li key={r.label} className={cn('flex items-center gap-1.5 text-xs', ok ? 'text-success-soft-fg' : 'text-fg-muted')}>
                      {ok ? <Check className="size-3.5" aria-hidden /> : <X className="size-3.5" aria-hidden />}
                      {r.label}
                      <span className="sr-only">{ok ? '(met)' : '(not met)'}</span>
                    </li>
                  )
                })}
              </ul>
            </div>
            <Input
              label="Confirm new password"
              type={show.next ? 'text' : 'password'}
              value={form.confirm}
              onChange={(e) => set('confirm', e.target.value)}
              error={errors.confirm}
              autoComplete="new-password"
            />
            <Button type="submit" loading={saving} disabled={!form.current || !form.next || !form.confirm}>
              Update password
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader
          title="Where you're signed in"
          description="Sign out anywhere you don't recognise."
          action={
            sessions && sessions.some((s) => !s.current) ? (
              <Button
                variant="outline"
                size="sm"
                loading={signingOut}
                onClick={async () => {
                  setSigningOut(true)
                  try {
                    const n = await signOutOtherSessions()
                    setSessions((s) => s && s.filter((x) => x.current))
                    toast.success(`Signed out of ${n} other session${n === 1 ? '' : 's'}`)
                  } catch (e) {
                    toast.error(errorMessage(e))
                  } finally {
                    setSigningOut(false)
                  }
                }}
              >
                Sign out others
              </Button>
            ) : undefined
          }
        />
        <CardContent className="pt-3">
          {!sessions && sessionsError ? (
            <div role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm text-fg-muted">
              Couldn't load your sign-ins.
              <button onClick={retry} className="cursor-pointer font-medium text-primary hover:underline">
                Try again
              </button>
            </div>
          ) : !sessions ? (
            <div className="space-y-2 py-1" aria-busy="true" aria-label="Loading sign-ins">
              <Skeleton className="h-12" />
              <Skeleton className="h-12" />
            </div>
          ) : null}
          <ul className="-mx-5 divide-y divide-border">
            {(sessions ?? []).map((s) => (
              <li key={s.id} className="flex items-center gap-3 px-5 py-3">
                <span className="flex size-9 items-center justify-center rounded-lg bg-surface-muted text-fg-muted">
                  {/iphone|android/i.test(s.device) ? <Smartphone className="size-4" aria-hidden /> : <Laptop className="size-4" aria-hidden />}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{s.device}</p>
                  <p className="text-xs text-fg-muted">
                    {[s.ipAddress, s.current ? 'Active now' : `Last active ${formatRelativeTime(s.lastActive ?? s.signedInAt)}`].filter(Boolean).join(' · ')}
                  </p>
                </div>
                {s.current ? (
                  <Badge variant="success" dot>This device</Badge>
                ) : (
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={endingId === s.id}
                    aria-label={`Sign out ${s.device}`}
                    onClick={async () => {
                      setEndingId(s.id)
                      try {
                        await signOutSession(s.id)
                        setSessions((list) => list && list.filter((x) => x.id !== s.id))
                        toast.success(`Signed out ${s.device}`)
                      } catch (e) {
                        toast.error(errorMessage(e))
                      } finally {
                        setEndingId(null)
                      }
                    }}
                  >
                    Sign out
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  )
}
