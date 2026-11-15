import { useEffect, useState, type FormEvent } from 'react'
import { useBlocker } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Avatar, Button, Card, CardContent, CardHeader, Input, Modal } from '@/components/ui'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { EMAIL_PATTERN, updateProfile, ValidationError } from '@/services/settings'

type Errors = Partial<Record<'fullName' | 'email' | 'organization', string>>

export function ProfileSection() {
  const user = useCurrentUser()
  const saved = { fullName: user.fullName, email: user.email, organization: user.organization ?? '' }
  const [form, setForm] = useState(saved)
  const [errors, setErrors] = useState<Errors>({})
  const [saving, setSaving] = useState(false)

  // "Dirty" = the form differs from what's saved. Derived, not stored, so it can never be out of date.
  const dirty = form.fullName !== saved.fullName || form.email !== saved.email || form.organization !== saved.organization

  // Unsaved-changes guard #1 — in-app navigation (other page, or another Settings tab via ?tab=).
  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && (currentLocation.pathname !== nextLocation.pathname || currentLocation.search !== nextLocation.search))

  // Guard #2 — closing or reloading the browser tab. Browsers show their own generic message.
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const set = (k: keyof typeof form, v: string) => {
    setForm((f) => ({ ...f, [k]: v }))
    setErrors((e) => ({ ...e, [k]: undefined }))
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const errs: Errors = {}
    if (form.fullName.trim().length < 2) errs.fullName = 'Enter your full name.'
    else if (form.fullName.length > 120) errs.fullName = 'Keep it under 120 characters.'
    if (!EMAIL_PATTERN.test(form.email.trim())) errs.email = 'Enter a valid email address.'
    if (form.organization.length > 160) errs.organization = 'Keep it under 160 characters.'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    try {
      await updateProfile(form)
      setForm((f) => ({ ...f, email: f.email.trim().toLowerCase(), fullName: f.fullName.trim(), organization: f.organization.trim() }))
      toast.success('Profile saved')
    } catch (err) {
      if (err instanceof ValidationError) setErrors({ [err.field]: err.message })
      else toast.error('Could not save your profile.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <CardHeader title="Profile" description="How you appear in ClauseWise and on reports." />
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-5">
          <div className="flex items-center gap-4">
            {/* Live preview: initials update as you type. */}
            <Avatar name={form.fullName || '?'} className="size-14 text-lg" />
            <div className="text-sm">
              <p className="font-medium">{form.fullName || 'Your name'}</p>
              <p className="text-fg-muted">{form.organization || 'No organisation'}</p>
            </div>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input label="Full name" value={form.fullName} onChange={(e) => set('fullName', e.target.value)} error={errors.fullName} autoComplete="name" />
            <Input label="Organisation (optional)" value={form.organization} onChange={(e) => set('organization', e.target.value)} error={errors.organization} autoComplete="organization" />
            <div className="sm:col-span-2">
              <Input
                label="Email"
                type="email"
                value={form.email}
                onChange={(e) => set('email', e.target.value)}
                error={errors.email}
                autoComplete="email"
                hint="Used to sign in. Changing it takes effect at once; there is no confirmation email yet."
              />
            </div>
          </div>
          <div className="flex items-center justify-end gap-2 border-t border-border pt-4">
            {dirty && <span className="mr-auto text-xs text-warning-soft-fg">Unsaved changes</span>}
            <Button
              variant="ghost"
              disabled={!dirty || saving}
              onClick={() => {
                setForm(saved)
                setErrors({})
              }}
            >
              Discard
            </Button>
            <Button type="submit" disabled={!dirty} loading={saving}>
              Save changes
            </Button>
          </div>
        </form>
      </CardContent>

      <Modal
        open={blocker.state === 'blocked'}
        onClose={() => blocker.reset?.()}
        size="sm"
        title="Discard unsaved changes?"
        description="You've edited your profile but haven't saved it."
        footer={
          <>
            <Button variant="outline" onClick={() => blocker.reset?.()}>Keep editing</Button>
            <Button variant="danger" onClick={() => blocker.proceed?.()}>Discard changes</Button>
          </>
        }
      />
    </Card>
  )
}
