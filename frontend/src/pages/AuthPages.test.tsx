/**
 * Step 8.4 — the sign-in and sign-up forms, drawn in jsdom and used the way a person would (typing, clicking).
 * The real services run; only `fetch` is fake (src/test/fakeApi.ts), so these tests also check what is sent to the API.
 */
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { PublicOnly } from '@/components/auth/RouteGuards'
import { logout } from '@/services/auth'
import { apiError, fakeApi, json } from '@/test/fakeApi'
import { LoginPage } from './LoginPage'
import { RegisterPage } from './RegisterPage'

const USER = { id: 5, email: 'asha@example.com', full_name: 'Asha Rao', organization: null, theme_preference: 'system', created_at: '2026-11-15T10:00:00Z' }
const PASSWORD = 'Fake-pass-123' // a made-up value: no real account, the API is fake

function show(path: '/login' | '/register', state: unknown = null) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: path, state }]}>
      <Routes>
        <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
        <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
        <Route path="/dashboard" element={<p>Dashboard page</p>} />
        <Route path="/contracts/7" element={<p>Contract 7 page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const email = () => screen.getByLabelText('Email')
const password = () => screen.getByLabelText('Password')

afterEach(() => {
  // The session lives in the auth module, which stays loaded between the tests of a file: sign out after each one.
  fakeApi(() => json(204))
  logout('user')
})

describe('sign-in form', () => {
  it('checks the fields itself before asking the API', async () => {
    const calls = fakeApi(() => json(500))
    const user = userEvent.setup()
    show('/login')
    await user.type(email(), 'not-an-email')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(screen.getByText('Enter a valid email address.')).toBeTruthy()
    expect(screen.getByText('Enter your password.')).toBeTruthy()
    expect(email().getAttribute('aria-invalid')).toBe('true') // screen readers hear that the field is wrong
    expect(calls).toEqual([])
    await user.type(email(), 'x') // typing clears the old messages
    expect(screen.queryByText('Enter a valid email address.')).toBeNull()
  })

  it('signs in and lands on the dashboard, sending the remember-me choice', async () => {
    const calls = fakeApi(() => json(200, { access_token: 'acc', refresh_token: null, user: USER }))
    const user = userEvent.setup()
    show('/login')
    await user.type(email(), 'asha@example.com')
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('checkbox', { name: 'Keep me signed in' })) // on by default → off
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Dashboard page')).toBeTruthy()
    expect(calls.map((c) => [c.method, c.path])).toEqual([['POST', '/auth/login']])
    expect(calls[0]!.body).toEqual({ email: 'asha@example.com', password: PASSWORD, remember_me: false, refresh_in_cookie: true })
  })

  it('goes back to the page you wanted before signing in, but never to another site', async () => {
    fakeApi(() => json(200, { access_token: 'acc', refresh_token: null, user: USER }))
    const user = userEvent.setup()
    show('/login', { from: '/contracts/7' })
    expect(screen.getByText('Sign in to continue where you left off.')).toBeTruthy()
    await user.type(email(), 'asha@example.com')
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Contract 7 page')).toBeTruthy()
  })

  it('ignores a "from" that points to another site (no open redirect)', async () => {
    fakeApi(() => json(200, { access_token: 'acc', refresh_token: null, user: USER }))
    const user = userEvent.setup()
    show('/login', { from: '//evil.example' })
    await user.type(email(), 'asha@example.com')
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Dashboard page')).toBeTruthy()
  })

  it('shows one message for a wrong password and empties the password field', async () => {
    fakeApi(() => apiError(401, 'INVALID_CREDENTIALS', 'Email or password is incorrect.'))
    const user = userEvent.setup()
    show('/login')
    await user.type(email(), 'asha@example.com')
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Email or password is incorrect.')
    expect((password() as HTMLInputElement).value).toBe('')
    expect(screen.getByRole('button', { name: 'Sign in' }).hasAttribute('disabled')).toBe(false)
  })

  it('when locked out, counts down and blocks only that email', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const calls = fakeApi(() => apiError(429, 'TOO_MANY_ATTEMPTS', 'Too many attempts.', { retry_after_seconds: 2 }))
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    show('/login')
    await user.type(email(), 'Asha@Example.com')
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    const button = screen.getByRole('button', { name: 'Sign in' })
    expect((await screen.findByRole('alert')).textContent).toContain('Too many attempts. Try again in 2 seconds.')
    expect(button.hasAttribute('disabled')).toBe(true)

    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(screen.getByRole('alert').textContent).toContain('Try again in 1 seconds.')

    // A different email is not locked (the server's rule is per email, too) …
    await user.clear(email())
    await user.type(email(), 'other@example.com')
    expect(button.hasAttribute('disabled')).toBe(false)
    // … and going back to the locked one locks the button again, until the time is up.
    await user.clear(email())
    await user.type(email(), 'asha@example.com')
    expect(button.hasAttribute('disabled')).toBe(true)
    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(button.hasAttribute('disabled')).toBe(false)
    expect(calls).toHaveLength(1)
  })

  it("shows the rate limit's own message, not \"wrong password\" (step 8.6)", async () => {
    const message = 'Too many sign-in attempts from your connection. Please wait 42 seconds and try again.'
    fakeApi(() => apiError(429, 'RATE_LIMITED', message, { retry_after_seconds: 42 }))
    const user = userEvent.setup()
    show('/login')
    await user.type(email(), 'asha@example.com')
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect((await screen.findByRole('alert')).textContent).toContain(message)
    expect(screen.queryByText('Email or password is incorrect.')).toBeNull()
  })

  it('says so when the API cannot be reached', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('Failed to fetch')))
    const user = userEvent.setup()
    show('/login')
    await user.type(email(), 'asha@example.com')
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect((await screen.findByRole('alert')).textContent).toContain("We couldn't reach the server. Check your connection and try again.")
    expect(screen.queryByText('Dashboard page')).toBeNull()
  })

  it('shows and hides the password, and explains password reset honestly', async () => {
    const user = userEvent.setup()
    show('/login')
    await user.type(password(), PASSWORD)
    expect(password().getAttribute('type')).toBe('password')
    await user.click(screen.getByRole('button', { name: 'Show password' }))
    expect(password().getAttribute('type')).toBe('text')
    await user.click(screen.getByRole('button', { name: 'Hide password' }))
    expect(password().getAttribute('type')).toBe('password')

    await user.click(screen.getByRole('button', { name: 'Forgot password?' }))
    expect(screen.getByRole('heading', { name: 'Reset your password' })).toBeTruthy()
    expect(screen.getByRole('status').textContent).toContain("isn't available yet") // no pretend "we sent you an email"
    await user.click(screen.getByRole('button', { name: /Back to sign in/ }))
    expect(screen.getByRole('heading', { name: 'Welcome back' })).toBeTruthy()
  })
})

describe('sign-up form', () => {
  const fill = async (user: ReturnType<typeof userEvent.setup>, values: { name?: string; email?: string; password?: string; confirm?: string }) => {
    if (values.name) await user.type(screen.getByLabelText('Full name'), values.name)
    if (values.email) await user.type(email(), values.email)
    if (values.password) await user.type(password(), values.password)
    if (values.confirm) await user.type(screen.getByLabelText('Confirm password'), values.confirm)
  }

  it('ticks off the password rules as you type', async () => {
    const user = userEvent.setup()
    show('/register')
    const rules = () => screen.getAllByRole('listitem').map((li) => li.textContent)
    expect(rules()).toEqual(['At least 8 characters(not met)', 'Contains a letter(not met)', 'Contains a number(not met)'])
    await user.type(password(), 'abc1')
    expect(rules()).toEqual(['At least 8 characters(not met)', 'Contains a letter(met)', 'Contains a number(met)'])
    await user.type(password(), 'defgh')
    expect(rules().every((r) => r?.endsWith('(met)'))).toBe(true)
  })

  it('lists every problem at once and sends nothing', async () => {
    const calls = fakeApi(() => json(500))
    const user = userEvent.setup()
    show('/register')
    await fill(user, { name: 'A', email: 'asha@', password: 'short', confirm: 'other' })
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(screen.getByText('Enter your full name.')).toBeTruthy()
    expect(screen.getByText('Enter a valid email address.')).toBeTruthy()
    expect(screen.getByText('Needs at least 8 characters, a number.')).toBeTruthy()
    expect(screen.getByText("Passwords don't match.")).toBeTruthy()
    expect(screen.getByText('Please accept the terms to continue.')).toBeTruthy()
    expect(calls).toEqual([])
  })

  it('creates the account, signs in and opens the dashboard', async () => {
    const calls = fakeApi((c) => (c.path === '/auth/register' ? json(201, USER) : json(200, { access_token: 'acc', refresh_token: null, user: USER })))
    const user = userEvent.setup()
    show('/register')
    await fill(user, { name: '  Asha Rao ', email: 'asha@example.com', password: PASSWORD, confirm: PASSWORD })
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('Dashboard page')).toBeTruthy()
    expect(calls.map((c) => c.path)).toEqual(['/auth/register', '/auth/login'])
    expect(calls[0]!.body).toEqual({ full_name: 'Asha Rao', email: 'asha@example.com', password: PASSWORD })
  })

  it('shows the rate limit message when too many accounts were made from this connection (step 8.6)', async () => {
    const message = 'Too many new accounts from your connection. Please wait 60 minutes and try again.'
    fakeApi(() => apiError(429, 'RATE_LIMITED', message, { retry_after_seconds: 3600 }))
    const user = userEvent.setup()
    show('/register')
    await fill(user, { name: 'Asha Rao', email: 'asha@example.com', password: PASSWORD, confirm: PASSWORD })
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect((await screen.findByRole('alert')).textContent).toContain(message)
  })

  it('puts the server\'s "email taken" answer under the email field, with a way to sign in instead', async () => {
    fakeApi(() => apiError(409, 'EMAIL_TAKEN', 'Email already registered.'))
    const user = userEvent.setup()
    show('/register')
    await fill(user, { name: 'Asha Rao', email: 'asha@example.com', password: PASSWORD, confirm: PASSWORD })
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('An account with this email already exists. Sign in instead?')).toBeTruthy()
    expect(email().getAttribute('aria-invalid')).toBe('true')
    await user.click(screen.getByRole('link', { name: 'Sign in instead' }))
    expect(screen.getByRole('heading', { name: 'Welcome back' })).toBeTruthy()
  })
})
