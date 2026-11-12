import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Eye, EyeOff, MailCheck } from 'lucide-react'
import { Button, Checkbox, Input } from '@/components/ui'
import { DEMO_PASSWORD, mockUser } from '@/mocks/user'
import { LockedError, login, requestPasswordReset } from '@/services/auth'
import { EMAIL_PATTERN, ValidationError } from '@/services/settings'

function ForgotPassword({ initialEmail, onBack }: { initialEmail: string; onBack: () => void }) {
  const [email, setEmail] = useState(initialEmail)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      await requestPasswordReset(email)
      setSent(true)
    } catch (err) {
      setError(err instanceof ValidationError ? err.message : 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <button onClick={onBack} className="mb-6 inline-flex cursor-pointer items-center gap-1.5 text-sm text-fg-muted hover:text-fg">
        <ArrowLeft className="size-4" aria-hidden /> Back to sign in
      </button>
      {sent ? (
        <div role="status">
          <MailCheck className="mb-4 size-10 text-success" aria-hidden />
          <h1 className="text-2xl font-semibold tracking-tight">Check your email</h1>
          {/* Same message whether or not the account exists (no account enumeration). */}
          <p className="mt-2 text-sm text-fg-muted">
            If an account exists for <span className="font-medium text-fg">{email.trim()}</span>, we've sent a link to reset the password. It expires in 30 minutes.
          </p>
        </div>
      ) : (
        <form onSubmit={submit} noValidate>
          <h1 className="text-2xl font-semibold tracking-tight">Reset your password</h1>
          <p className="mt-2 mb-6 text-sm text-fg-muted">Enter your email and we'll send you a reset link.</p>
          <Input label="Email" type="email" autoComplete="email" value={email} onChange={(e) => {
              setEmail(e.target.value)
              setError(null)
            }} error={error ?? undefined} autoFocus />
          <Button type="submit" className="mt-5 w-full" loading={busy}>
            Send reset link
          </Button>
        </form>
      )}
    </div>
  )
}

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

  if (forgot) return <ForgotPassword initialEmail={email} onBack={() => setForgot(false)} />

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
          <p className="mt-1">{mockUser.email}</p>
          <button
            type="button"
            onClick={() => {
              setEmail(mockUser.email)
              setPassword(DEMO_PASSWORD)
              setErrors({})
            }}
            className="mt-2 cursor-pointer font-medium text-primary hover:underline"
          >
            Fill in the demo account
          </button>
        </div>
      )}
    </div>
  )
}
