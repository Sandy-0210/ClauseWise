/** Step 7.1 — API records → frontend types, and the "data changed" signal. */
import { describe, expect, it, vi } from 'vitest'
import { changeVersion, emitChange, onChange } from './changes'
import { decimal, toActivity, toClause, toContract, toDecimalString, toUser, type ApiContract } from './mappers'

const apiContract: ApiContract = {
  id: 7,
  title: 'Rental agreement',
  contract_type: 'rental',
  status: 'active',
  counterparty: null,
  effective_date: '2026-02-01',
  expiry_date: '2027-01-31',
  auto_renewal: false,
  notice_period_days: 60,
  contract_value: '240000.00',
  currency: 'INR',
  risk_score: 62,
  risk_level: 'medium',
  open_risks: 4,
  is_favorite: true,
  created_at: '2026-11-15T10:00:00Z',
  updated_at: '2026-11-15T10:00:00Z',
}

describe('mappers', () => {
  it('converts a contract: camelCase names, money from its exact string, empty stays empty', () => {
    expect(toContract(apiContract)).toEqual({
      id: 7, title: 'Rental agreement', contractType: 'rental', status: 'active', counterparty: null, effectiveDate: '2026-02-01',
      expiryDate: '2027-01-31', autoRenewal: false, noticePeriodDays: 60, contractValue: 240000, currency: 'INR', riskScore: 62,
      riskLevel: 'medium', openRisks: 4, isFavorite: true, createdAt: '2026-11-15T10:00:00Z',
    })
  })

  it('reads decimals and writes them back with 2 places', () => {
    expect([decimal('1500000.50'), decimal(null), decimal(''), decimal('abc')]).toEqual([1500000.5, null, null, null])
    expect([toDecimalString(240000), toDecimalString(null)]).toEqual(['240000.00', null])
  })

  it('keeps who wrote a clause explanation', () => {
    const clause = toClause({ id: 1, clause_type: 'payment', title: 'Rent', original_text: '…', plain_english: 'You pay Rs. 25,000.', plain_english_source: 'ai', page_number: 1, importance: 'high', confidence: '0.95' })
    expect([clause.plainEnglishSource, clause.confidence]).toEqual(['ai', 0.95])
  })

  it('maps the user and leaves out activity it has no icon for', () => {
    expect(toUser({ id: 1, email: 'a@b.in', full_name: 'Asha', organization: null, theme_preference: 'system', created_at: '' })).toEqual({ id: 1, fullName: 'Asha', email: 'a@b.in', organization: undefined })
    expect(toActivity({ id: 1, action: 'uploaded', message: 'Uploaded Lease', contract_id: 3, created_at: 'x' })?.action).toBe('uploaded')
    expect(toActivity({ id: 2, action: 'something_new', message: '…', contract_id: null, created_at: 'x' })).toBeNull()
  })
})

describe('data changed signal', () => {
  it('tells only the screens that show that data, including data that changes with it', () => {
    const reminders = vi.fn()
    const reports = vi.fn()
    const stopReminders = onChange(['reminders'], reminders)
    const stopReports = onChange(['reports'], reports)
    const before = changeVersion(['reminders'])

    emitChange('documents') // an upload's analysis creates reminders too
    expect(reminders).toHaveBeenCalledOnce()
    expect(reports).not.toHaveBeenCalled()
    expect(changeVersion(['reminders'])).toBe(before + 1)

    stopReminders()
    stopReports()
    emitChange('reminders')
    expect(reminders).toHaveBeenCalledOnce() // unsubscribed
  })
})
