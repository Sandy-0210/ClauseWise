import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { AlertCircle, Check, Eye, EyeOff, X } from 'lucide-react'
import { Button, Checkbox, Input } from '@/components/ui'
import { cn } from '@/lib/utils'
import { register } from '@/services/auth'
import { EMAIL_PATTERN, passwordProblems, ValidationError } from '@/services/settings'

const RULES = [
  { label: 'At least 8 characters', test: (p: string) => p.length >= 8 },
  { label: 'Contains a letter', test: (p: string) => /[A-Za-z]/.test(p) },
  { label: 'Contains a number', test: (p: string) => /\d/.test(p) },
]

type Field = 'fullName' | 'email' | 'password' | 'confirm' | 'terms' | 'form'

export function RegisterPage() {
  const location = useLocation()
  const [form, setForm] = useState({ fullName: '', email: '', password: '', confirm: '' })
  const [terms, setTerms] = useState(false)
  const [show, setShow] = useState(false)
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({})
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    document.title = 'Create account · ClauseWise'
  }, [])

  const set = (k: keyof typeof form, v: string) => {
    setForm((f) => ({ ...f, [k]: v }))
    setErrors((e) => ({ ...e, [k]: undefined, form: undefined }))
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    // Same rules as the backend's Pydantic schema (FR-1.1, FR-1.2) — checked here for instant feedback.
    const errs: typeof errors = {}
    if (form.fullName.trim().length < 2) errs.fullName = 'Enter your full name.'
    if (!EMAIL_PATTERN.test(form.email.trim())) errs.email = 'Enter a valid email address.'
    const problems = passwordProblems(form.password)
    if (problems.length) errs.password = `Needs ${problems.join(', ')}.`
    if (form.confirm !== form.password) errs.confirm = "Passwords don't match."
    if (!terms) errs.terms = 'Please accept the terms to continue.'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      await register(form)
      // <PublicOnly> redirects as soon as the new session exists.
    } catch (err) {
      setErrors(err instanceof ValidationError ? { [err.field]: err.message } : { form: 'Something went wrong. Please try again.' })
      setBusy(false)
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">Create your account</h1>
      <p className="mt-2 text-sm text-fg-muted">Start understanding your contracts in minutes.</p>

      {errors.form && (
        <p role="alert" className="mt-6 flex gap-2 rounded-lg bg-danger-soft px-3 py-2.5 text-sm text-danger-soft-fg">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden /> {errors.form}
        </p>
      )}

      <form onSubmit={submit} noValidate className="mt-6 space-y-4">
        <Input label="Full name" autoComplete="name" value={form.fullName} onChange={(e) => set('fullName', e.target.value)} error={errors.fullName} autoFocus />
        <Input label="Email" type="email" autoComplete="email" value={form.email} onChange={(e) => set('email', e.target.value)} error={errors.email} />
        {errors.email?.includes('already exists') && (
          <p className="-mt-2 text-xs">
            <Link to="/login" state={location.state} className="font-medium text-primary hover:underline">Sign in instead</Link>
          </p>
        )}
        <div>
          <Input
            label="Password"
            type={show ? 'text' : 'password'}
            autoComplete="new-password"
            value={form.password}
            onChange={(e) => set('password', e.target.value)}
            error={errors.password}
            rightSlot={
              <button type="button" onClick={() => setShow((s) => !s)} aria-pressed={show} aria-label={show ? 'Hide password' : 'Show password'} className="cursor-pointer rounded-md p-1.5 text-fg-subtle hover:text-fg">
                {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
              </button>
            }
          />
          <ul className="mt-2 grid grid-cols-1 gap-1 sm:grid-cols-3" aria-label="Password requirements">
            {RULES.map((r) => {
              const ok = r.test(form.password)
              return (
                <li key={r.label} className={cn('flex items-center gap-1 text-xs', ok ? 'text-success-soft-fg' : 'text-fg-muted')}>
                  {ok ? <Check className="size-3.5" aria-hidden /> : <X className="size-3.5" aria-hidden />}
                  {r.label}
                  <span className="sr-only">{ok ? '(met)' : '(not met)'}</span>
                </li>
              )
            })}
          </ul>
        </div>
        <Input label="Confirm password" type={show ? 'text' : 'password'} autoComplete="new-password" value={form.confirm} onChange={(e) => set('confirm', e.target.value)} error={errors.confirm} />

        <div>
          <label className="flex cursor-pointer items-start gap-2.5 text-sm text-fg-muted">
            <Checkbox
              className="mt-0.5"
              checked={terms}
              onChange={(e) => {
                setTerms(e.target.checked)
                setErrors((x) => ({ ...x, terms: undefined }))
              }}
              aria-invalid={!!errors.terms}
              aria-describedby={errors.terms ? 'terms-error' : undefined}
            />
            <span>
              I agree to the Terms of Service and Privacy Policy, and I understand ClauseWise gives AI assistance, not legal advice.
            </span>
          </label>
          {errors.terms && (
            <p id="terms-error" role="alert" className="mt-1.5 text-xs text-danger-soft-fg">
              {errors.terms}
            </p>
          )}
        </div>

        <Button type="submit" className="w-full" loading={busy}>
          Create account
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-fg-muted">
        Already have an account?{' '}
        <Link to="/login" state={location.state} className="font-medium text-primary hover:underline">
          Sign in
        </Link>
      </p>
    </div>
  )
}
