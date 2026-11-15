import { formatCompactINR, formatDate } from '@/lib/format'
import type {
  Clause,
  Contract,
  ContractDetails,
  ContractType,
  ExtractedEntity,
  PaymentObligation,
  RiskAssessment,
  RiskLevel,
} from '@/types'
import { daysFromNow } from './dates'

/**
 * Mock AI analysis for every contract.
 * Instead of hand-writing 15 analyses, each contract TYPE has one realistic template that is
 * filled in with that contract's own facts (party, dates, amounts, notice period).
 * In Phase 6 this whole file is replaced by real LLM output stored in MySQL.
 */

type ClauseSeed = Omit<Clause, 'id' | 'confidence'> & { confidence?: number }
type RiskSeed = Omit<RiskAssessment, 'id' | 'clauseId' | 'severity' | 'reviewStatus'> & { clauseIndex: number }

interface Template {
  summary: (c: Contract) => string
  detailed: (c: Contract) => string[]
  governingLaw: string
  clauses: (c: Contract) => ClauseSeed[]
  /** Ordered most → least serious; a contract gets as many as its `openRisks`. */
  risks: (c: Contract) => RiskSeed[]
  payments: (c: Contract) => Omit<PaymentObligation, 'id'>[]
}

const inr = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`
const notice = (c: Contract) => c.noticePeriodDays ?? 30
const end = (c: Contract) => (c.expiryDate ? formatDate(c.expiryDate) : 'no fixed end date')

const templates: Record<ContractType, Template> = {
  rental: {
    summary: (c) =>
      `A lease between Sharma Design Studio (tenant) and ${c.counterparty} (landlord) running until ${end(c)}. Rent is about ${inr((c.contractValue ?? 0) / 12)} per month. ${c.autoRenewal ? `It renews automatically unless you give ${notice(c)} days' written notice.` : 'It does not renew automatically.'}`,
    detailed: (c) => [
      `The premises are leased for commercial use only (design studio). Sub-letting needs the landlord's written consent.`,
      `Monthly rent of ${inr((c.contractValue ?? 0) / 12)} is due by the 5th of each month. Late payment attracts 2% interest per month.`,
      `A refundable security deposit equal to three months' rent is held by the landlord and returned within 30 days of handover, less deductions for damage.`,
      c.autoRenewal
        ? `The lease renews for another 11 months with a 10% rent increase unless either party gives ${notice(c)} days' notice before ${end(c)}.`
        : `The lease ends on ${end(c)}; any extension needs a new agreement.`,
      `The tenant handles minor repairs; structural repairs are the landlord's responsibility.`,
    ],
    governingLaw: 'Laws of India; courts at Bengaluru',
    clauses: (c) => [
      { clauseType: 'payment', title: 'Rent and late payment', importance: 'high', pageNumber: 2,
        originalText: `The Lessee shall pay a monthly rent of ${inr((c.contractValue ?? 0) / 12)} on or before the 5th day of each English calendar month. Any delay shall attract interest at the rate of 2% (two percent) per month on the outstanding amount.`,
        plainEnglish: `Pay rent by the 5th every month. If you are late, you pay 2% extra per month on what you owe — that's about 24% a year, which is high.` },
      { clauseType: 'security_deposit', title: 'Security deposit', importance: 'medium', pageNumber: 2,
        originalText: `The Lessee has deposited a sum equivalent to three (3) months' rent as interest-free refundable security, to be refunded within thirty (30) days of the Lessee vacating the premises, subject to deductions for damages, if any.`,
        plainEnglish: `You paid three months' rent as a deposit. You get it back (without interest) within 30 days of moving out, minus any damage costs.` },
      { clauseType: 'renewal', title: c.autoRenewal ? 'Automatic renewal' : 'Renewal', importance: 'high', pageNumber: 3,
        originalText: c.autoRenewal
          ? `This Lease shall stand automatically renewed for a further period of eleven (11) months at an enhanced rent of 10% over the last paid rent, unless either party gives written notice of not less than ${notice(c)} days prior to expiry.`
          : `This Lease shall not be renewed except by a fresh written agreement executed by both parties.`,
        plainEnglish: c.autoRenewal
          ? `If nobody gives ${notice(c)} days' written notice before ${end(c)}, the lease continues for 11 more months and rent goes up 10%.`
          : `The lease simply ends; to stay you must sign a new agreement.` },
      { clauseType: 'termination', title: 'Early termination', importance: 'high', pageNumber: 4,
        originalText: `Either party may terminate this Lease by giving ${notice(c)} days' written notice. The Lessee shall not terminate during the lock-in period of six (6) months from the commencement date.`,
        plainEnglish: `Either side can end the lease with ${notice(c)} days' written notice — but you cannot leave during the first 6 months.` },
      { clauseType: 'maintenance', title: 'Repairs and maintenance', importance: 'low', pageNumber: 4,
        originalText: `Day-to-day repairs including electrical fittings and plumbing shall be borne by the Lessee. Structural repairs shall be the responsibility of the Lessor.`,
        plainEnglish: `Small repairs (lights, taps) are your cost. Big structural repairs (walls, roof) are the landlord's.` },
      { clauseType: 'governing_law', title: 'Jurisdiction', importance: 'low', pageNumber: 5,
        originalText: `This Lease shall be governed by the laws of India and the courts at Bengaluru shall have exclusive jurisdiction.`,
        plainEnglish: `Indian law applies, and any court case happens in Bengaluru.` },
    ],
    risks: (c) => [
      { clauseIndex: 2, title: 'Auto-renewal with 10% rent increase', category: 'financial', pageNumber: 3,
        explanation: `The lease renews itself with a 10% rent increase unless notice is given ${notice(c)} days before expiry. Missing that window locks you in for 11 more months.`,
        recommendation: `Set a reminder for the notice deadline. If you plan to stay, ask the landlord to cap the increase at 5%.` },
      { clauseIndex: 0, title: 'High late-payment interest (24% a year)', category: 'financial', pageNumber: 2,
        explanation: `2% per month is well above typical commercial rates.`,
        recommendation: `Ask to reduce it to 1% per month, or add a 7-day grace period.` },
      { clauseIndex: 1, title: 'Vague deposit deductions', category: 'legal', pageNumber: 2,
        explanation: `"Deductions for damages" isn't defined, and there's no joint inspection, so disputes about the deposit are likely.`,
        recommendation: `Ask for a move-in inventory with photos and a joint inspection at handover.` },
    ],
    payments: (c) => [
      { description: 'Monthly rent', amount: (c.contractValue ?? 0) / 12, currency: 'INR', frequency: 'monthly', nextDueDate: daysFromNow(5), dueRule: 'On or before the 5th of every month', pageNumber: 2 },
      { description: 'Security deposit (refundable)', amount: ((c.contractValue ?? 0) / 12) * 3, currency: 'INR', frequency: 'one_time', nextDueDate: null, dueRule: 'Paid at signing; refunded within 30 days of vacating', pageNumber: 2 },
    ],
  },

  service: {
    summary: (c) =>
      `A services agreement under which ${c.counterparty} provides services to Sharma Design Studio until ${end(c)}, worth about ${formatCompactINR(c.contractValue ?? 0)} in total. ${c.autoRenewal ? `It auto-renews unless cancelled ${notice(c)} days before the end date.` : ''} Liability and data-protection terms favour the provider.`,
    detailed: (c) => [
      `${c.counterparty} provides the services described in Schedule A, with service levels in Schedule B.`,
      `Fees are invoiced monthly in advance and payable within 15 days. Prices may rise once a year by up to 8%.`,
      `The provider's total liability is limited to fees paid in the previous 3 months; the client's liability is not capped.`,
      `Either party may terminate for convenience with ${notice(c)} days' notice; early termination fees may apply.`,
      `Disputes go to arbitration in Mumbai under the Arbitration and Conciliation Act, 1996.`,
    ],
    governingLaw: 'Laws of India; arbitration seated in Mumbai',
    clauses: (c) => [
      { clauseType: 'payment', title: 'Fees and invoicing', importance: 'high', pageNumber: 3,
        originalText: `Fees shall be invoiced monthly in advance and are payable within fifteen (15) days of invoice. The Provider may revise the fees annually by up to eight percent (8%).`,
        plainEnglish: `You pay each month before the service, within 15 days of the bill. The price can go up by up to 8% each year.` },
      { clauseType: 'liability', title: 'Limitation of liability', importance: 'high', pageNumber: 6,
        originalText: `The Provider's aggregate liability shall not exceed the fees paid by the Client in the three (3) months preceding the claim. Nothing in this Agreement limits the Client's liability.`,
        plainEnglish: `If the provider causes you a loss, the most you can recover is 3 months of fees. Your own liability to them has no limit.` },
      { clauseType: 'indemnity', title: 'Indemnity', importance: 'high', pageNumber: 6,
        originalText: `The Client shall indemnify and hold harmless the Provider against all claims, losses and expenses arising out of the Client's use of the Services.`,
        plainEnglish: `If anyone sues the provider because of how you used the service, you pay their costs. There's no matching promise from the provider.` },
      { clauseType: 'confidentiality', title: 'Confidentiality and data', importance: 'medium', pageNumber: 7,
        originalText: `Each party shall keep confidential the other's Confidential Information. The Provider may process Client data using sub-processors located outside India.`,
        plainEnglish: `Both sides keep each other's information secret, but the provider can store your data with other companies outside India.` },
      { clauseType: 'renewal', title: 'Term and renewal', importance: 'medium', pageNumber: 2,
        originalText: c.autoRenewal
          ? `This Agreement renews automatically for successive twelve (12) month terms unless either party gives ${notice(c)} days' written notice of non-renewal.`
          : `This Agreement expires on the end date unless extended in writing.`,
        plainEnglish: c.autoRenewal ? `It renews for another year unless you cancel ${notice(c)} days before ${end(c)}.` : `It ends on ${end(c)} unless both sides agree to extend.` },
      { clauseType: 'dispute_resolution', title: 'Arbitration', importance: 'low', pageNumber: 9,
        originalText: `Any dispute shall be referred to a sole arbitrator under the Arbitration and Conciliation Act, 1996, seated in Mumbai.`,
        plainEnglish: `Disagreements are decided by a private arbitrator in Mumbai, not a public court.` },
    ],
    risks: (c) => [
      { clauseIndex: 1, title: 'Provider liability capped at 3 months of fees', category: 'liability', pageNumber: 6,
        explanation: `If an outage or data breach causes a large loss, you can recover at most about ${formatCompactINR(((c.contractValue ?? 0) / 12) * 3)}.`,
        recommendation: `Ask for a cap of 12 months' fees, with no cap for data breaches or confidentiality violations.` },
      { clauseIndex: 2, title: 'One-sided indemnity', category: 'legal', pageNumber: 6,
        explanation: `Only you promise to cover the other side's losses; the provider gives no indemnity for its own negligence or IP infringement.`,
        recommendation: `Request a mutual indemnity, especially for IP infringement claims.` },
      { clauseIndex: 3, title: 'Data stored outside India', category: 'privacy', pageNumber: 7,
        explanation: `Client data may go to overseas sub-processors with no list or approval right, which can matter under the DPDP Act, 2023.`,
        recommendation: `Ask for a list of sub-processors and the right to object to new ones.` },
      { clauseIndex: 0, title: 'Annual price increase up to 8%', category: 'financial', pageNumber: 3,
        explanation: `Fees can rise every year without your approval.`,
        recommendation: `Ask to link increases to inflation (CPI) or cap them at 5%.` },
    ],
    payments: (c) => [
      { description: 'Monthly service fee', amount: (c.contractValue ?? 0) / 12, currency: 'INR', frequency: 'monthly', nextDueDate: daysFromNow(9), dueRule: 'Invoiced monthly in advance; due within 15 days', pageNumber: 3 },
    ],
  },

  freelance: {
    summary: (c) =>
      `A freelance agreement with ${c.counterparty} for creative work until ${end(c)}, paid in milestones totalling ${formatCompactINR(c.contractValue ?? 0)}. Intellectual property transfers only after full payment.`,
    detailed: (c) => [
      `${c.counterparty} delivers the work described in the brief across three milestones.`,
      `Each milestone is invoiced on approval and payable within 7 days.`,
      `Copyright in final deliverables transfers to the studio only after the last payment; drafts stay with the freelancer.`,
      `Either party may end the agreement with ${notice(c)} days' notice; completed work must be paid for.`,
    ],
    governingLaw: 'Laws of India; courts at Bengaluru',
    clauses: (c) => [
      { clauseType: 'payment', title: 'Milestone payments', importance: 'high', pageNumber: 2,
        originalText: `The Client shall pay the Fees in three (3) milestones of equal value, each payable within seven (7) days of written approval of the corresponding deliverable.`,
        plainEnglish: `The fee of ${formatCompactINR(c.contractValue ?? 0)} is split into 3 equal parts, each paid within 7 days of you approving that stage.` },
      { clauseType: 'intellectual_property', title: 'Ownership of the work', importance: 'high', pageNumber: 3,
        originalText: `All intellectual property in the Final Deliverables shall vest in the Client upon receipt of full and final payment. The Freelancer retains rights in preliminary sketches and unused concepts.`,
        plainEnglish: `You own the final artwork only after paying everything. The freelancer keeps rough drafts and ideas you didn't use.` },
      { clauseType: 'termination', title: 'Termination', importance: 'medium', pageNumber: 4,
        originalText: `Either party may terminate this Agreement upon ${notice(c)} days' written notice. The Client shall pay for all work completed up to the date of termination.`,
        plainEnglish: `Either side can stop with ${notice(c)} days' notice; you still pay for work already done.` },
      { clauseType: 'confidentiality', title: 'Confidentiality', importance: 'low', pageNumber: 4,
        originalText: `The Freelancer shall not disclose any Client information, except that the Freelancer may display the Final Deliverables in their professional portfolio.`,
        plainEnglish: `The freelancer keeps your information private but may show the finished work in their portfolio.` },
    ],
    risks: () => [
      { clauseIndex: 1, title: 'IP transfers only after final payment', category: 'legal', pageNumber: 3,
        explanation: `Until the last milestone is paid, you don't own the work — a payment dispute could block you from using it.`,
        recommendation: `Ask for a licence to use each approved milestone as soon as it's paid.` },
      { clauseIndex: 3, title: 'Portfolio use of client work', category: 'privacy', pageNumber: 4,
        explanation: `The freelancer can publish your deliverables, which may reveal unreleased brand work.`,
        recommendation: `Add "only after public launch, with written consent".` },
    ],
    payments: (c) => [
      { description: 'Milestone 2 — illustrations', amount: (c.contractValue ?? 0) / 3, currency: 'INR', frequency: 'milestone', nextDueDate: daysFromNow(17), dueRule: 'Within 7 days of approval', pageNumber: 2 },
      { description: 'Milestone 3 — final files', amount: (c.contractValue ?? 0) / 3, currency: 'INR', frequency: 'milestone', nextDueDate: null, dueRule: 'Within 7 days of approval', pageNumber: 2 },
    ],
  },

  nda: {
    summary: (c) =>
      `A non-disclosure agreement with ${c.counterparty}, effective until ${end(c)}. Both sides must keep shared business information confidential, with obligations lasting 2 years after the agreement ends.`,
    detailed: () => [
      `Confidential Information covers business, technical and financial information shared in any form.`,
      `Standard exclusions apply: public information, information already known, or independently developed.`,
      `Obligations survive for two (2) years after expiry.`,
      `Breach allows the other party to seek an injunction in addition to damages.`,
    ],
    governingLaw: 'Laws of India; courts at Mumbai',
    clauses: () => [
      { clauseType: 'confidentiality', title: 'Definition of confidential information', importance: 'high', pageNumber: 1,
        originalText: `"Confidential Information" means all information disclosed by either party, whether oral, written or electronic, that is marked or would reasonably be considered confidential.`,
        plainEnglish: `Almost anything shared that a reasonable person would see as secret counts — even if it isn't labelled "confidential".` },
      { clauseType: 'non_solicitation', title: 'Non-solicitation of employees', importance: 'medium', pageNumber: 2,
        originalText: `During the term and for twelve (12) months thereafter, neither party shall solicit or hire any employee of the other party.`,
        plainEnglish: `For the agreement period plus a year, neither side may try to hire the other's staff.` },
      { clauseType: 'other', title: 'Survival', importance: 'medium', pageNumber: 2,
        originalText: `The obligations of confidentiality shall survive for a period of two (2) years from the date of expiry or termination of this Agreement.`,
        plainEnglish: `You must keep secrets for 2 more years after the agreement ends.` },
      { clauseType: 'governing_law', title: 'Governing law', importance: 'low', pageNumber: 3,
        originalText: `This Agreement is governed by the laws of India. Courts at Mumbai shall have exclusive jurisdiction.`,
        plainEnglish: `Indian law applies; cases are heard in Mumbai.` },
    ],
    risks: () => [
      { clauseIndex: 0, title: 'Very broad definition of confidential information', category: 'legal', pageNumber: 1,
        explanation: `Oral, unmarked information counts, so it's hard to know what you must protect.`,
        recommendation: `Ask that oral disclosures be confirmed in writing within 30 days to be covered.` },
      { clauseIndex: 1, title: 'Hiring restriction on both sides', category: 'operational', pageNumber: 2,
        explanation: `You can't hire anyone from their team for a year after the NDA ends, even if they apply to you.`,
        recommendation: `Exclude people who respond to public job adverts.` },
    ],
    payments: () => [],
  },

  employment: {
    summary: (c) =>
      `An employment contract with ${c.counterparty} with no fixed end date. Salary is about ${inr((c.contractValue ?? 0) / 12)} per month, with ${notice(c)} days' notice to resign or terminate and a 12-month non-compete.`,
    detailed: (c) => [
      `Full-time role with a 6-month probation period.`,
      `Annual CTC of ${formatCompactINR(c.contractValue ?? 0)}, paid monthly on the last working day.`,
      `Notice period of ${notice(c)} days for either side after probation.`,
      `Non-compete for 12 months after leaving, within India.`,
    ],
    governingLaw: 'Laws of India; Karnataka Shops and Establishments Act',
    clauses: (c) => [
      { clauseType: 'payment', title: 'Compensation', importance: 'high', pageNumber: 2,
        originalText: `The Employee shall receive an annual cost-to-company of ${inr(c.contractValue ?? 0)}, payable in monthly instalments on the last working day of each month.`,
        plainEnglish: `Salary is ${inr((c.contractValue ?? 0) / 12)} a month, paid on the last working day.` },
      { clauseType: 'termination', title: 'Notice period', importance: 'high', pageNumber: 3,
        originalText: `After confirmation, either party may terminate employment by giving ${notice(c)} days' written notice or salary in lieu thereof.`,
        plainEnglish: `Either side must give ${notice(c)} days' notice, or pay that much salary instead.` },
      { clauseType: 'non_compete', title: 'Non-compete', importance: 'high', pageNumber: 4,
        originalText: `For twelve (12) months after cessation of employment, the Employee shall not engage with any competing design business within India.`,
        plainEnglish: `For a year after leaving, the employee shouldn't work for a competing design firm in India.` },
      { clauseType: 'intellectual_property', title: 'Work product', importance: 'medium', pageNumber: 4,
        originalText: `All work created in the course of employment shall be the exclusive property of the Company.`,
        plainEnglish: `Anything created for the job belongs to the company.` },
    ],
    risks: () => [
      { clauseIndex: 2, title: 'Non-compete may not be enforceable', category: 'legal', pageNumber: 4,
        explanation: `Under Section 27 of the Indian Contract Act, post-employment non-competes are usually unenforceable, so you may be relying on a protection you don't have.`,
        recommendation: `Rely on confidentiality and non-solicitation clauses instead; consider asking a lawyer.` },
    ],
    payments: (c) => [
      { description: 'Monthly salary', amount: (c.contractValue ?? 0) / 12, currency: 'INR', frequency: 'monthly', nextDueDate: daysFromNow(19), dueRule: 'Last working day of each month', pageNumber: 2 },
    ],
  },

  loan: {
    summary: (c) =>
      `A business equipment loan of ${formatCompactINR(c.contractValue ?? 0)} from ${c.counterparty}, repaid in monthly EMIs until ${end(c)}. Includes a prepayment penalty and a personal guarantee.`,
    detailed: () => [
      `Loan secured against the purchased equipment (hypothecation).`,
      `Floating interest rate linked to the bank's MCLR plus 2.5%.`,
      `Prepayment within the first 24 months attracts a 4% charge.`,
      `The proprietor provides a personal guarantee.`,
    ],
    governingLaw: 'Laws of India; DRT Bengaluru',
    clauses: () => [
      { clauseType: 'payment', title: 'EMI and interest', importance: 'high', pageNumber: 2,
        originalText: `The Borrower shall repay the Loan in equated monthly instalments of ₹48,500 on the 3rd of every month. Interest shall be at MCLR + 2.5% per annum, floating.`,
        plainEnglish: `Pay ₹48,500 on the 3rd of each month. The interest rate can change when the bank's base rate changes.` },
      { clauseType: 'other', title: 'Prepayment charges', importance: 'medium', pageNumber: 3,
        originalText: `Any prepayment within twenty-four (24) months of disbursement shall attract a charge of 4% on the amount prepaid.`,
        plainEnglish: `Paying the loan off early in the first 2 years costs an extra 4%.` },
      { clauseType: 'liability', title: 'Personal guarantee', importance: 'high', pageNumber: 4,
        originalText: `The Guarantor unconditionally guarantees repayment of all amounts due under this Agreement.`,
        plainEnglish: `If the business can't pay, the owner personally must.` },
    ],
    risks: () => [
      { clauseIndex: 2, title: 'Unlimited personal guarantee', category: 'financial', pageNumber: 4,
        explanation: `Your personal assets are at risk if the business defaults.`,
        recommendation: `Ask to limit the guarantee to the outstanding principal, or release it after 24 on-time EMIs.` },
      { clauseIndex: 0, title: 'Floating interest rate', category: 'financial', pageNumber: 2,
        explanation: `EMIs can rise if rates go up.`,
        recommendation: `Ask about a fixed-rate option or a rate cap.` },
    ],
    payments: () => [
      { description: 'Loan EMI', amount: 48_500, currency: 'INR', frequency: 'monthly', nextDueDate: daysFromNow(22), dueRule: '3rd of every month', pageNumber: 2 },
    ],
  },

  partnership: {
    summary: (c) =>
      `A brand partnership with ${c.counterparty} until ${end(c)}, worth ${formatCompactINR(c.contractValue ?? 0)}. Revenue is shared quarterly and both brands' logos may be used only as approved.`,
    detailed: () => [
      `Joint campaign with co-branded packaging designed by the studio.`,
      `Fixed fee plus 5% of campaign revenue, settled quarterly.`,
      `Each party's trademarks may be used only in pre-approved materials.`,
    ],
    governingLaw: 'Laws of India; courts at Bengaluru',
    clauses: () => [
      { clauseType: 'payment', title: 'Fees and revenue share', importance: 'high', pageNumber: 2,
        originalText: `The Partner shall pay a fixed fee in four quarterly instalments and a revenue share of 5% of net campaign sales, reconciled quarterly.`,
        plainEnglish: `You get a fixed fee in 4 quarterly parts, plus 5% of campaign sales.` },
      { clauseType: 'intellectual_property', title: 'Trademark use', importance: 'medium', pageNumber: 3,
        originalText: `Neither party shall use the other's trademarks except in materials approved in writing in advance.`,
        plainEnglish: `Neither side can use the other's logo without written approval each time.` },
    ],
    risks: () => [],
    payments: (c) => [
      { description: 'Quarterly fixed fee', amount: (c.contractValue ?? 0) / 4, currency: 'INR', frequency: 'quarterly', nextDueDate: daysFromNow(34), dueRule: 'Within 15 days of quarter end', pageNumber: 2 },
    ],
  },

  other: {
    summary: (c) => `An agreement with ${c.counterparty}.`,
    detailed: () => [],
    governingLaw: 'Laws of India',
    clauses: () => [],
    risks: () => [],
    payments: () => [],
  },
}

/** Lower the severity one step for each later risk, so the first risk matches the contract's overall level. */
const LEVELS: RiskLevel[] = ['low', 'medium', 'high', 'critical']
function severityFor(level: RiskLevel, index: number): RiskLevel {
  return LEVELS[Math.max(0, LEVELS.indexOf(level) - index)]!
}

const fileName = (c: Contract) =>
  `${c.title.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 48)}.pdf`

/** Build the full analysis for one contract (ids are derived from the contract id so they stay stable). */
export function buildContractDetails(c: Contract): Omit<ContractDetails, 'reminders'> {
  const t = templates[c.contractType]
  const base = c.id * 100
  // No AI results while processing, or when processing failed (status 'draft').
  const noAnalysis = c.status === 'processing' || c.status === 'draft'

  const clauses: Clause[] = noAnalysis ? [] : t.clauses(c).map((s, i) => ({ ...s, id: base + i, confidence: s.confidence ?? [0.96, 0.91, 0.88, 0.93, 0.79, 0.85][i % 6]! }))

  const risks: RiskAssessment[] = c.riskLevel
    ? t.risks(c).slice(0, c.openRisks).map((r, i) => ({
        id: base + 50 + i,
        clauseId: clauses[r.clauseIndex]?.id ?? null,
        title: r.title,
        category: r.category,
        severity: severityFor(c.riskLevel!, i),
        explanation: r.explanation,
        recommendation: r.recommendation,
        pageNumber: r.pageNumber,
        reviewStatus: 'open',
      }))
    : []

  const entities: ExtractedEntity[] =
    noAnalysis
      ? []
      : [
          { id: base + 80, entityType: 'party', label: 'Party (you)', rawValue: 'Sharma Design Studio', normalizedValue: null, pageNumber: 1, confidence: 0.98, userVerified: true },
          { id: base + 81, entityType: 'party', label: 'Counterparty', rawValue: c.counterparty ?? '—', normalizedValue: null, pageNumber: 1, confidence: 0.97, userVerified: false },
          { id: base + 82, entityType: 'effective_date', label: 'Effective date', rawValue: c.effectiveDate ? formatDate(c.effectiveDate) : '—', normalizedValue: c.effectiveDate, pageNumber: 1, confidence: 0.95, userVerified: false },
          ...(c.expiryDate
            ? [{ id: base + 83, entityType: 'expiry_date' as const, label: 'Expiry date', rawValue: formatDate(c.expiryDate), normalizedValue: c.expiryDate, pageNumber: 2, confidence: 0.92, userVerified: false }]
            : []),
          ...(c.noticePeriodDays
            ? [{ id: base + 84, entityType: 'notice_period' as const, label: 'Notice period', rawValue: `${c.noticePeriodDays} days' written notice`, normalizedValue: String(c.noticePeriodDays), pageNumber: c.contractType === 'rental' ? 4 : 3, confidence: 0.89, userVerified: false }]
            : []),
          ...(c.contractValue
            ? [{ id: base + 85, entityType: 'payment_amount' as const, label: 'Total value', rawValue: inr(c.contractValue), normalizedValue: String(c.contractValue), pageNumber: 2, confidence: 0.68, userVerified: false }]
            : []),
          { id: base + 86, entityType: 'governing_law', label: 'Governing law', rawValue: t.governingLaw, normalizedValue: null, pageNumber: clauses.at(-1)?.pageNumber ?? 1, confidence: 0.9, userVerified: false },
        ]

  // Build "extracted text" pages from the clauses, so page references in the UI point at real text.
  const pageCount = Math.max(3, ...clauses.map((cl) => cl.pageNumber)) + 1
  const pages = Array.from({ length: pageCount }, (_, i) => {
    const n = i + 1
    const header =
      n === 1
        ? `${c.title.toUpperCase()}\n\nThis Agreement is made on ${c.effectiveDate ? formatDate(c.effectiveDate) : '—'} between Sharma Design Studio, Bengaluru ("Client") and ${c.counterparty} ("${c.contractType === 'rental' ? 'Lessor' : 'Counterparty'}").`
        : ''
    const body = clauses.filter((cl) => cl.pageNumber === n).map((cl) => `${cl.title.toUpperCase()}\n${cl.originalText}`)
    const text = [header, ...body].filter(Boolean).join('\n\n') || (n === pageCount ? 'IN WITNESS WHEREOF the parties have signed this Agreement on the date first written above.\n\nSigned: ____________________     Signed: ____________________' : 'Schedules and definitions.')
    return { pageNumber: n, text }
  })

  return {
    contract: c,
    executiveSummary: noAnalysis ? '' : t.summary(c),
    detailedSummary: noAnalysis ? [] : t.detailed(c),
    governingLaw: noAnalysis ? null : t.governingLaw,
    entities,
    clauses,
    risks,
    payments: noAnalysis ? [] : t.payments(c).map((p, i) => ({ ...p, id: base + 90 + i })),
    documents: [
      {
        id: base + 99,
        originalFilename: fileName(c),
        fileSizeBytes: 180_000 + pageCount * 92_000,
        pageCount,
        isScanned: c.contractType === 'rental',
        status: c.status === 'processing' ? 'embedding' : c.status === 'draft' ? 'failed' : 'completed',
        uploadedAt: c.createdAt,
        pages,
      },
    ],
  }
}
