import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Eye, EyeOff, Info, KeyRound } from 'lucide-react'
import { Button, Checkbox, Input } from '@/components/ui'
import { lastSignOutReason, LockedError, login } from '@/services/auth'
import { EMAIL_PATTERN, ValidationError } from '@/services/settings'

/**
 * "Forgot password?" — honest for now: there is no email service in this project yet (no SMTP account, nothing that
 * could send a reset link), so instead of pretending "we've sent you an email", say what to do.
 */
function ForgotPassword({ onBack }: { onBack: () => void }) {
  return (
    <div>
      <button onClick={onBack} className="mb-6 inline-flex cursor-pointer items-center gap-1.5 text-sm text-fg-muted hover:text-fg">
        <ArrowLeft className="size-4" aria-hidden /> Back to sign in
      </button>
      <div role="status">
        <KeyRound className="mb-4 size-10 text-fg-subtle" aria-hidden />
        <h1 className="text-2xl font-semibold tracking-tight">Reset your password</h1>
        <p className="mt-2 text-sm text-fg-muted">
          Password reset by email isn't available yet. If you're signed in on another device, change the password in{' '}
          <span className="font-medium text-fg">Settings → Security</span>. Otherwise, ask the person who runs this ClauseWise
          installation to reset it for you.
        </p>
      </div>
    </div>
  )
}

/** The account `python -m scripts.seed` creates (backend/seed/sample_data.json). Its password is never in frontend code. */
const DEMO_EMAIL = 'priya.sharma@example.com'

export function LoginPage() {
  const location = useLocation()
  const cameFrom = (location.state as { from?: string } | null)?.from
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [show, setShow] = useState(false)
  const [errors, setErrors] = useState<{ email?: string; password?: string; form?: string }>({})
  const [busy, setBusy] = useState(false)
  // Lockout is PER EMAIL (like the server's rule): remember which email is locked, so a typo'd or
  // attacked address doesn't stop you signing in with your real one.
  const [lock, setLock] = useState<{ email: string; seconds: number } | null>(null)
  const lockedFor = lock && lock.email === email.trim().toLowerCase() ? lock.seconds : 0
  const [forgot, setForgot] = useState(false)

  // Count down while locked out after too many failed attempts.
  useEffect(() => {
    if (!lock || lock.seconds <= 0) return
    const t = setTimeout(() => setLock((l) => (l && l.seconds > 1 ? { ...l, seconds: l.seconds - 1 } : null)), 1000)
    return () => clearTimeout(t)
  }, [lock])

  useEffect(() => {
    document.title = 'Sign in · ClauseWise'
  }, [])

  if (forgot) return <ForgotPassword onBack={() => setForgot(false)} />

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const errs: typeof errors = {}
    if (!EMAIL_PATTERN.test(email.trim())) errs.email = 'Enter a valid email address.'
    if (!password) errs.password = 'Enter your password.'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      await login(email, password, remember)
      // No navigate() here: <PublicOnly> sees the new session and redirects (to `from` or the dashboard).
    } catch (err) {
      setPassword('') // don't leave a wrong password in the field
      if (err instanceof LockedError) {
        setLock({ email: email.trim().toLowerCase(), seconds: err.secondsLeft })
        setErrors({ form: err.message })
      } else {
        setErrors({ form: err instanceof ValidationError ? err.message : 'Something went wrong. Please try again.' })
      }
      setBusy(false)
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">Welcome back</h1>
      <p className="mt-2 text-sm text-fg-muted">{cameFrom ? 'Sign in to continue where you left off.' : 'Sign in to your ClauseWise account.'}</p>

      {/* The session ended on its own (expired, signed out on another device, password changed elsewhere). */}
      {lastSignOutReason === 'expired' && !errors.form && lockedFor === 0 && (
        <p role="status" className="mt-6 flex gap-2 rounded-lg bg-surface-muted px-3 py-2.5 text-sm text-fg-muted">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
          Your session ended. Please sign in again.
        </p>
      )}

      {(errors.form || lockedFor > 0) && (
        <p role="alert" className="mt-6 flex gap-2 rounded-lg bg-danger-soft px-3 py-2.5 text-sm text-danger-soft-fg">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {lockedFor > 0 ? `Too many attempts. Try again in ${lockedFor} seconds.` : errors.form}
        </p>
      )}

      <form onSubmit={submit} noValidate className="mt-6 space-y-4">
        <Input label="Email" type="email" autoComplete="email" value={email} onChange={(e) => {
            setEmail(e.target.value)
            setErrors({})
          }} error={errors.email} autoFocus />
        <div>
          <Input
            label="Password"
            type={show ? 'text' : 'password'}
            autoComplete="current-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value)
              setErrors({})
            }}
            error={errors.password}
            rightSlot={
              <button type="button" onClick={() => setShow((s) => !s)} aria-pressed={show} aria-label={show ? 'Hide password' : 'Show password'} className="cursor-pointer rounded-md p-1.5 text-fg-subtle hover:text-fg">
                {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
              </button>
            }
          />
        </div>
        <div className="flex items-center justify-between gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-sm text-fg-muted">
            <Checkbox checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Keep me signed in
          </label>
          <button type="button" onClick={() => setForgot(true)} className="cursor-pointer text-sm font-medium text-primary hover:underline">
            Forgot password?
          </button>
        </div>
        <Button type="submit" className="w-full" loading={busy} disabled={lockedFor > 0}>
          Sign in
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-fg-muted">
        New to ClauseWise?{' '}
        <Link to="/register" state={location.state} className="font-medium text-primary hover:underline">
          Create an account
        </Link>
      </p>

      {/* Development only: never shipped in a production build (import.meta.env.DEV is false there). */}
      {import.meta.env.DEV && (
        <div className="mt-8 rounded-xl border border-dashed border-border-strong p-4 text-xs text-fg-muted">
          <p className="font-medium text-fg">Demo account (development only)</p>
          <p className="mt-1">
            {DEMO_EMAIL} · the password is <code className="font-mono">SEED_DEMO_PASSWORD</code> in <code className="font-mono">backend/.env</code>
          </p>
          <button
            type="button"
            onClick={() => {
              setEmail(DEMO_EMAIL)
              setErrors({})
            }}
            className="mt-2 cursor-pointer font-medium text-primary hover:underline"
          >
            Fill in the demo email
          </button>
        </div>
      )}
    </div>
  )
}
