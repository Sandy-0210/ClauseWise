/**
 * Step 8.4 — the Contracts page: filters, the address bar, and the loading / empty / error states.
 * The real page, hook (useContractQuery) and services run; only `fetch` is fake.
 */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { apiError, fakeApi, json, type Call } from '@/test/fakeApi'
import { ContractsPage } from './ContractsPage'

const COUNTS = { all: 2, active: 1, expiring_soon: 1, expired: 0, archived: 0 }

function contract(id: number, title: string) {
  return {
    id, title, contract_type: 'rental', status: 'active', counterparty: 'Prestige Estates', effective_date: '2026-01-01', expiry_date: '2027-01-01',
    auto_renewal: false, notice_period_days: 60, contract_value: '45000.00', currency: 'INR', risk_score: 42, risk_level: 'medium',
    open_risks: 1, is_favorite: false, created_at: '2026-11-01T10:00:00Z', updated_at: '2026-11-01T10:00:00Z',
  }
}

const page = (items: ReturnType<typeof contract>[], counts = COUNTS) => json(200, { items, total: items.length, page: 1, page_size: 10, total_pages: 1, status_counts: counts })
const TWO = [contract(1, 'Flat lease — Indiranagar'), contract(2, 'Cloud hosting agreement')]

/** Shows the address bar's query string, so a test can check the filters are kept in the URL. */
function Address() {
  return <output data-testid="address">{useLocation().search}</output>
}

function show(url = '/contracts') {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/contracts" element={<><ContractsPage /><Address /></>} />
        <Route path="/upload" element={<p>Upload page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const address = () => screen.getByTestId('address').textContent
const lists = (calls: Call[]) => calls.filter((c) => c.path === '/contracts')
const lastList = (calls: Call[]) => Object.fromEntries(lists(calls).at(-1)!.query)

describe('loading and showing contracts', () => {
  it('shows a skeleton, then the rows and the count on each tab', async () => {
    const calls = fakeApi(() => page(TWO))
    show()
    expect(screen.getByLabelText('Loading contracts')).toBeTruthy()
    expect((await screen.findAllByRole('link', { name: 'Flat lease — Indiranagar' })).length).toBeGreaterThan(0)
    expect(screen.queryByLabelText('Loading contracts')).toBeNull()
    expect(screen.getByRole('tab', { name: /^Expiring soon\s*1$/ })).toBeTruthy()
    expect(lastList(calls)).toEqual({ status: 'all', sort_by: 'created_at', order: 'desc', page: '1', page_size: '10' })
  })

  it('reads the filters from a link and ignores values it does not know', async () => {
    const calls = fakeApi(() => page(TWO))
    show('/contracts?status=expiring_soon&type=<script>&risk=high&sort=drop%20table&page=-4')
    await screen.findAllByRole('link', { name: 'Flat lease — Indiranagar' })
    expect(lastList(calls)).toEqual({ status: 'expiring_soon', risk_level: 'high', sort_by: 'created_at', order: 'desc', page: '1', page_size: '10' })
    expect(screen.getByRole('tab', { name: /Expiring soon/ }).getAttribute('aria-selected')).toBe('true')
  })
})

describe('filters', () => {
  it('searches after you stop typing — one request, not one per key', async () => {
    const calls = fakeApi(() => page(TWO))
    const user = userEvent.setup()
    show()
    await screen.findAllByRole('link', { name: 'Flat lease — Indiranagar' })
    await user.type(screen.getByLabelText('Search contracts'), 'lease')
    await waitFor(() => expect(address()).toBe('?q=lease'))
    await waitFor(() => expect(lastList(calls).search).toBe('lease'))
    expect(lists(calls).map((c) => c.query.get('search'))).toEqual([null, 'lease'])

    await user.click(screen.getByRole('button', { name: 'Clear search' }))
    await waitFor(() => expect(address()).toBe(''))
  })

  it('sends each filter to the API, keeps it in the URL and starts again at page 1', async () => {
    const calls = fakeApi(() => page(TWO))
    const user = userEvent.setup()
    show('/contracts?page=3')
    await screen.findAllByRole('link', { name: 'Flat lease — Indiranagar' })

    await user.selectOptions(screen.getByLabelText('Contract type'), 'rental')
    await user.selectOptions(screen.getByLabelText('Risk level'), 'critical')
    await user.selectOptions(screen.getByLabelText('Sort by'), 'expiryDate:asc')
    await user.click(screen.getByRole('button', { name: 'Favourites' }))
    await user.click(screen.getByRole('tab', { name: /Active/ }))

    expect(new URLSearchParams(address()!).toString()).toBe('type=rental&risk=critical&sort=expiryDate&order=asc&fav=1&status=active')
    await waitFor(() =>
      expect(lastList(calls)).toEqual({
        status: 'active', contract_type: 'rental', risk_level: 'critical', favorites_only: 'true', sort_by: 'expiry_date', order: 'asc', page: '1', page_size: '10',
      }),
    )
    expect(screen.getByRole('button', { name: 'Favourites' }).getAttribute('aria-pressed')).toBe('true')

    // "Clear filters" empties the URL; the next request is the plain list again.
    await user.click(screen.getAllByRole('button', { name: 'Clear filters' })[0]!)
    expect(address()).toBe('')
    await waitFor(() => expect(lastList(calls)).toEqual({ status: 'all', sort_by: 'created_at', order: 'desc', page: '1', page_size: '10' }))
  })
})

describe('empty and error states', () => {
  it('a brand-new account is pointed to the upload page', async () => {
    fakeApi(() => page([], { all: 0, active: 0, expiring_soon: 0, expired: 0, archived: 0 }))
    const user = userEvent.setup()
    show()
    const empty = (await screen.findByRole('heading', { name: 'No contracts yet' })).parentElement!
    await user.click(within(empty).getByRole('button', { name: 'Upload contract' }))
    expect(screen.getByText('Upload page')).toBeTruthy()
  })

  it('a search with no results says what was searched and offers to clear it', async () => {
    const calls = fakeApi((c) => (c.query.get('search') ? page([]) : page(TWO)))
    const user = userEvent.setup()
    show('/contracts?q=zzz')
    expect(await screen.findByRole('heading', { name: 'No contracts match' })).toBeTruthy()
    expect(screen.getByText('Nothing found for "zzz" with the current filters.')).toBeTruthy()
    const empty = screen.getByRole('heading', { name: 'No contracts match' }).parentElement!
    await user.click(within(empty).getByRole('button', { name: 'Clear filters' }))
    expect((await screen.findAllByRole('link', { name: 'Flat lease — Indiranagar' })).length).toBeGreaterThan(0)
    expect(lastList(calls).search).toBeUndefined()
  })

  it('an empty tab says which tab, with a way back to all contracts', async () => {
    fakeApi((c) => (c.query.get('status') === 'archived' ? page([]) : page(TWO)))
    const user = userEvent.setup()
    show('/contracts?status=archived')
    expect(await screen.findByRole('heading', { name: 'No archived contracts' })).toBeTruthy()
    expect(screen.getByText('Contracts you archive will appear here.')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'View all contracts' }))
    expect((await screen.findAllByRole('link', { name: 'Cloud hosting agreement' })).length).toBeGreaterThan(0)
  })

  it('a failed load shows the reason and "Try again" loads it again', async () => {
    let fail = true
    const calls = fakeApi(() => (fail ? apiError(500, 'INTERNAL_ERROR', 'The server is having trouble right now.') : page(TWO)))
    const user = userEvent.setup()
    show()
    expect(await screen.findByRole('heading', { name: "Couldn't load contracts" })).toBeTruthy()
    expect(screen.getByText('The server is having trouble right now.')).toBeTruthy()
    fail = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect((await screen.findAllByRole('link', { name: 'Flat lease — Indiranagar' })).length).toBeGreaterThan(0)
    expect(screen.queryByRole('heading', { name: "Couldn't load contracts" })).toBeNull()
    expect(lists(calls)).toHaveLength(2)
  })
})
