import type { Contract } from '@/types'
import { daysFromNow } from './dates'

/**
 * Realistic mock contracts for Priya's design studio.
 * Every page in Phase 1 reads from this one list, so numbers stay consistent across pages.
 */
export const mockContracts: Omit<Contract, 'isFavorite'>[] = [
  {
    id: 101, title: 'Office Lease — Indiranagar Studio', contractType: 'rental', status: 'expiring_soon',
    counterparty: 'Prestige Estates Pvt Ltd', effectiveDate: daysFromNow(-353), expiryDate: daysFromNow(12),
    autoRenewal: true, noticePeriodDays: 60, contractValue: 1_080_000, currency: 'INR',
    riskScore: 72, riskLevel: 'high', openRisks: 3, createdAt: daysFromNow(-120),
  },
  {
    id: 102, title: 'Master Services Agreement — CloudNine Hosting', contractType: 'service', status: 'active',
    counterparty: 'CloudNine Technologies', effectiveDate: daysFromNow(-200), expiryDate: daysFromNow(165),
    autoRenewal: true, noticePeriodDays: 90, contractValue: 2_400_000, currency: 'INR',
    riskScore: 81, riskLevel: 'critical', openRisks: 4, createdAt: daysFromNow(-1),
  },
  {
    id: 103, title: 'Freelance Agreement — Arjun Mehta (Illustration)', contractType: 'freelance', status: 'active',
    counterparty: 'Arjun Mehta', effectiveDate: daysFromNow(-45), expiryDate: daysFromNow(140),
    autoRenewal: false, noticePeriodDays: 15, contractValue: 360_000, currency: 'INR',
    riskScore: 64, riskLevel: 'high', openRisks: 2, createdAt: daysFromNow(-2),
  },
  {
    id: 104, title: 'Mutual NDA — Lumen Retail', contractType: 'nda', status: 'active',
    counterparty: 'Lumen Retail Pvt Ltd', effectiveDate: daysFromNow(-90), expiryDate: daysFromNow(640),
    autoRenewal: false, noticePeriodDays: null, contractValue: null, currency: 'INR',
    riskScore: 18, riskLevel: 'low', openRisks: 0, createdAt: daysFromNow(-90),
  },
  {
    id: 105, title: 'Employment Contract — Kavya Iyer (Senior Designer)', contractType: 'employment', status: 'active',
    counterparty: 'Kavya Iyer', effectiveDate: daysFromNow(-410), expiryDate: null,
    autoRenewal: null, noticePeriodDays: 60, contractValue: 1_800_000, currency: 'INR',
    riskScore: 46, riskLevel: 'medium', openRisks: 1, createdAt: daysFromNow(-410),
  },
  {
    id: 106, title: 'Software Licence — Figma Organization', contractType: 'service', status: 'expiring_soon',
    counterparty: 'Figma, Inc.', effectiveDate: daysFromNow(-339), expiryDate: daysFromNow(26),
    autoRenewal: true, noticePeriodDays: 30, contractValue: 540_000, currency: 'INR',
    riskScore: 38, riskLevel: 'medium', openRisks: 1, createdAt: daysFromNow(-339),
  },
  {
    id: 107, title: 'Equipment Loan — HDFC Business', contractType: 'loan', status: 'active',
    counterparty: 'HDFC Bank Ltd', effectiveDate: daysFromNow(-300), expiryDate: daysFromNow(795),
    autoRenewal: false, noticePeriodDays: null, contractValue: 1_500_000, currency: 'INR',
    riskScore: 55, riskLevel: 'medium', openRisks: 2, createdAt: daysFromNow(-300),
  },
  {
    id: 108, title: 'Brand Partnership — Chai Point', contractType: 'partnership', status: 'active',
    counterparty: 'Chai Point (Mountain Trail Foods)', effectiveDate: daysFromNow(-60), expiryDate: daysFromNow(305),
    autoRenewal: false, noticePeriodDays: 30, contractValue: 950_000, currency: 'INR',
    riskScore: 29, riskLevel: 'low', openRisks: 0, createdAt: daysFromNow(-60),
  },
  {
    id: 109, title: 'Website Redesign SOW — Lumen Retail', contractType: 'service', status: 'active',
    counterparty: 'Lumen Retail Pvt Ltd', effectiveDate: daysFromNow(-30), expiryDate: daysFromNow(60),
    autoRenewal: false, noticePeriodDays: 14, contractValue: 720_000, currency: 'INR',
    riskScore: 41, riskLevel: 'medium', openRisks: 1, createdAt: daysFromNow(-30),
  },
  {
    id: 110, title: 'Warehouse Storage Agreement', contractType: 'rental', status: 'expired',
    counterparty: 'SafeStore Logistics', effectiveDate: daysFromNow(-380), expiryDate: daysFromNow(-15),
    autoRenewal: false, noticePeriodDays: 30, contractValue: 180_000, currency: 'INR',
    riskScore: 33, riskLevel: 'medium', openRisks: 0, createdAt: daysFromNow(-380),
  },
  {
    id: 111, title: 'Photography Licence — Studio Raaga', contractType: 'freelance', status: 'active',
    counterparty: 'Studio Raaga', effectiveDate: daysFromNow(-20), expiryDate: daysFromNow(95),
    autoRenewal: false, noticePeriodDays: 7, contractValue: 120_000, currency: 'INR',
    riskScore: 22, riskLevel: 'low', openRisks: 0, createdAt: daysFromNow(-20),
  },
  {
    id: 112, title: 'NDA — Northwind Ventures (Pitch)', contractType: 'nda', status: 'active',
    counterparty: 'Northwind Ventures', effectiveDate: daysFromNow(-10), expiryDate: daysFromNow(355),
    autoRenewal: false, noticePeriodDays: null, contractValue: null, currency: 'INR',
    riskScore: 58, riskLevel: 'high', openRisks: 2, createdAt: daysFromNow(-10),
  },
  {
    id: 113, title: 'Payroll Services Agreement — Zeta Payroll', contractType: 'service', status: 'active',
    counterparty: 'Zeta Payroll Solutions', effectiveDate: daysFromNow(-150), expiryDate: daysFromNow(215),
    autoRenewal: true, noticePeriodDays: 45, contractValue: 300_000, currency: 'INR',
    riskScore: 49, riskLevel: 'medium', openRisks: 1, createdAt: daysFromNow(-150),
  },
  {
    id: 114, title: 'Co-working Desk Agreement — WeWork Galaxy', contractType: 'rental', status: 'active',
    counterparty: 'WeWork India', effectiveDate: daysFromNow(-100), expiryDate: daysFromNow(80),
    autoRenewal: true, noticePeriodDays: 30, contractValue: 264_000, currency: 'INR',
    riskScore: 26, riskLevel: 'low', openRisks: 0, createdAt: daysFromNow(-100),
  },
  {
    id: 115, title: 'Vendor Agreement — PrintHaus', contractType: 'service', status: 'processing',
    counterparty: 'PrintHaus Pvt Ltd', effectiveDate: daysFromNow(0), expiryDate: null,
    autoRenewal: null, noticePeriodDays: null, contractValue: null, currency: 'INR',
    riskScore: null, riskLevel: null, openRisks: 0, createdAt: daysFromNow(0),
  },
]
