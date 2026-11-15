# AI clause explanations and summaries — hand review (step 6.7)

The number check (step 6.5) proves every number in an AI text is in the contract. It cannot prove the
**meaning** is right. In 6.7 every explanation llama3 wrote was read next to its clause and marked:

- **correct**: says what the clause says;
- **imprecise**: right gist, but loses or blurs a detail a reader could rely on;
- **wrong**: a reader would come away with the wrong idea (wrong party, wrong amount, wrong kind of limit, a dropped "automatically");
- **refused**: the checks threw the text away, so no explanation is stored (safe, but unhelpful).

Model: llama3 (8B) through Ollama, temperature 0. Reviewer: the developer, by hand, 2026-11-15.

## Samples (4 contracts, 35 clauses) — tuned on these

| Round | Correct | Imprecise | Wrong | Refused |
|---|---|---|---|---|
| Before 6.7 (6.5 prompt) | 25 | 6 | 3 | 1 |
| After 6.7 | 31 | 2 | 2 | 0 |

**Wrong before:** Inspection ("you must tell the landlord 24 hours before they inspect": it is the other way round),
Service term ("renews automatically" left out, which is the clause's main point), Liability (a money cap called a "timeframe").
**Wrong after:** NDA Remedies (says the *disclosing* party breaks the agreement and then seeks an injunction), Annexure A
(says Pixel Works LLP pays, but the clause only names it as the account holder, i.e. the payee). Both are clauses that don't say outright who pays or who breaches.
**Imprecise after:** NDA Exclusions (drops "independently developed"), Notice period ("paying the other party's salary"
for "salary in lieu of notice").

Summaries (4): before, 1 was wrong. It called the Rs. 2,00,000 training-bond repayment a "joining fee", and the NDA summary was imprecise.
After: 0 wrong, 1 imprecise (employment: "a training bond of Rs. 2,00,000" without saying when it is owed).
A middle round also showed "major repairs are the tenant's responsibility" (the landlord pays). The root cause was ours, not
the model's: see the payment-description fix below.

## Held-out: the demo contracts (14 contracts, 67 clauses)

The demo contracts were written in Phase 1, before any of these prompts. One change was made AFTER seeing them (the
placeholder fix), so the final demo numbers are not fully held out. Both runs are reported.

Many demo clauses come from shared templates, so the same text appears several times. Counts are per clause.

| Run | Correct | Imprecise | Wrong | Refused |
|---|---|---|---|---|
| First run with the 6.7 prompt (never tuned on these) | 56 | 6 | 0 | 5 |
| After the placeholder fix (made after seeing this run) | 61 | 6 | 0 | 0 |

The 5 refused were the three 12-month auto-renewal clauses and the two non-solicitation clauses. All of them had "[Party]" placeholders, and the retry
didn't remove them. **Imprecise:** milestone payments ×2 ("after the other party approves": it is the Client who approves),
the personal guarantee ("promises to pay back": a guarantor pays only if the borrower doesn't), the revenue share
("four equal parts": "equal" isn't written), the EMI clause (MCLR expanded wrongly) and the notice period ("the other party's
salary").

**Summaries (14):** 3 fell back to the template, because llama3 computed numbers (Rs. 27,00,000 = 3 × the rent; "12") and the number
check refused them. That is correct by design, since the template summary is right. Of the 11 written by llama3: 6 correct, 3 imprecise
("not hire each other's staff **or clients**", where the clause says employees; "Mumbai is a neutral location"; "the parties agree to pay each
other nothing"), and **2 wrong**. Both said "only the provider has to cover the client's losses" when the client indemnifies the
provider. The cause was the risk text the summary is given ("Only one side has to cover the other's losses"), which didn't say which side.
The checklist now names the sides from the clause ("Only the Client has to cover the Provider's losses…"). Re-run on those two contracts, both
summaries state it correctly.

## What changed (and why)

1. **Explain prompt.** Third person with the clause's own names for the parties (writing to "you" made the model guess which
   side the reader is on: "if you're the tenant…"). It also says: keep who does what, who pays whom and who notifies whom; keep conditions such as
   automatic renewal, exceptions, deadlines and limits; a liability limit is an amount of money; don't calculate new numbers.
   Role examples in the prompt were tried and removed, because they leaked ("As the tenant, you will work 9:30 to 6:30" in a job offer).
2. **Numbers written as words are checked too.** "two (2) consecutive months" had become "three months straight", which a
   digits-only check can't see. "twenty-four" counts as 24. "one" is skipped because it is mostly not a number ("no one").
3. **One retry with feedback.** At temperature 0 the model writes the same text every time, so "explain again" could never fix
   a computed number ("12 monthly instalments"). Now a failed text gets one retry that names the problem: the stray numbers, or
   a placeholder. If the retry fails too, nothing is stored.
4. **Placeholders.** For clauses that name no party, llama3 wrote "[Party]" / "{Other Party}" even when told not to. These are
   replaced with "a party" / "the other party". Other placeholders ("Party B", "e.g.") trigger the retry.
5. **Payment descriptions (rules, `facts.payment_description`).** Dropping every small word turned "cost to company" into
   "cost company", and "…of joining, you shall repay" into "joining you repay". The summary prompt received that as
   "joining you repay — Rs. 2,00,000 once", and llama3 turned it into "a one-time payment upon joining". Descriptions now come from the
   part of the sentence after its last comma, with small words trimmed only at the edges and the clause title added when the
   phrase doesn't name it: "you shall repay (training bond)", "annual cost to company (compensation)". This also improves
   reminder titles ("Pay monthly instalments (fees): Rs. 20,000").
6. **Indemnity risk names the sides** (`risks.one_sided_indemnity`): "Only the Client has to cover the Provider's losses and legal
   costs, not the other way round." The generic wording let llama3 reverse it in two held-out summaries.
7. **Summary bullets.** A trailing label copied from the facts list ("… (Risk: medium)") is removed.

## Tried and not adopted

- **llama3 as a checker** ("is this explanation supported by the clause?"). On 12 hand-made cases (6 right, 6 wrong) it caught
  3 of the 6 wrong ones and rejected 1 of the 6 right ones (8/12). That is not reliable enough to act as a gate, and it would double the time.

## What this means for users

AI explanations are good but not guaranteed. They are stored with `plain_english_source = "ai"`, the original clause text is always
next to them, and the user can correct them (`PATCH /clauses/{id}`, source `user`). The frontend (Phase 7) should label
them "AI-written: check against the clause".

Reproduce: the review scripts ran `analyze` → `llm_summary` / `explain` with `get_llm()` on `backend/samples/*.pdf` and
on the demo contracts in `backend/seed/sample_data.json`. The verdicts are hand judgements, so they are not re-computed by a script.
