import { useState, type FormEvent } from 'react'
import { Button, Input, Modal, Select } from '@/components/ui'
import { contractTypeLabels } from '@/lib/format'
import type { ContractPatch } from '@/services/contractDetails'
import type { Contract, ContractType } from '@/types'

interface Props {
  contract: Contract
  open: boolean
  onClose: () => void
  onSave: (patch: ContractPatch) => Promise<void>
}

type Errors = Partial<Record<'title' | 'counterparty' | 'expiryDate' | 'noticePeriodDays' | 'contractValue', string>>

const typeOptions = Object.entries(contractTypeLabels).map(([value, label]) => ({ value, label }))

/**
 * Let the user correct what the AI extracted (FR-3.6).
 * The form holds its own copy of the values ("controlled inputs") and only saves on submit.
 * The parent renders it with key={contract.id + open} so it starts fresh every time it opens.
 */
export function EditContractModal({ contract, open, onClose, onSave }: Props) {
  const [form, setForm] = useState({
    title: contract.title,
    counterparty: contract.counterparty ?? '',
    contractType: contract.contractType,
    effectiveDate: contract.effectiveDate ?? '',
    expiryDate: contract.expiryDate ?? '',
    noticePeriodDays: contract.noticePeriodDays?.toString() ?? '',
    contractValue: contract.contractValue?.toString() ?? '',
    autoRenewal: contract.autoRenewal ?? false,
  })
  const [errors, setErrors] = useState<Errors>({})
  const [saving, setSaving] = useState(false)

  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((f) => ({ ...f, [key]: value }))

  /** Same rules the backend's Pydantic schema will enforce — the frontend check is for fast feedback only. */
  function validate(): Errors {
    const e: Errors = {}
    if (!form.title.trim()) e.title = 'Title is required.'
    else if (form.title.length > 255) e.title = 'Keep the title under 255 characters.'
    if (form.counterparty.length > 255) e.counterparty = 'Keep the name under 255 characters.'
    if (form.expiryDate && form.effectiveDate && form.expiryDate <= form.effectiveDate) e.expiryDate = 'Expiry must be after the effective date.'
    if (form.noticePeriodDays && (!/^\d+$/.test(form.noticePeriodDays) || Number(form.noticePeriodDays) > 365)) e.noticePeriodDays = 'Enter whole days between 0 and 365.'
    if (form.contractValue && !(Number(form.contractValue) >= 0)) e.contractValue = 'Enter a positive amount.'
    return e
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const e = validate()
    setErrors(e)
    if (Object.keys(e).length) return
    setSaving(true)
    try {
      await onSave({
      title: form.title.trim(),
      counterparty: form.counterparty.trim() || null, // the AI may not have found one; empty stays empty
      contractType: form.contractType,
      effectiveDate: form.effectiveDate || null,
      expiryDate: form.expiryDate || null,
      noticePeriodDays: form.noticePeriodDays ? Number(form.noticePeriodDays) : null,
      contractValue: form.contractValue ? Number(form.contractValue) : null,
      autoRenewal: form.autoRenewal,
      })
    } finally {
      setSaving(false) // even after a failed save, so the user can try again
    }
  }

  return (
    <Modal
      open={open}
      onClose={() => !saving && onClose()}
      size="lg"
      title="Edit contract details"
      description="Correct anything the AI got wrong. Your changes are marked as verified."
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" form="edit-contract" loading={saving}>
            Save changes
          </Button>
        </>
      }
    >
      <form id="edit-contract" onSubmit={submit} noValidate className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Input label="Title" value={form.title} onChange={(e) => set('title', e.target.value)} error={errors.title} autoFocus />
        </div>
        <Input label="Counterparty" value={form.counterparty} onChange={(e) => set('counterparty', e.target.value)} error={errors.counterparty} />
        <Select label="Contract type" value={form.contractType} onChange={(e) => set('contractType', e.target.value as ContractType)} options={typeOptions} />
        <Input label="Effective date" type="date" value={form.effectiveDate} onChange={(e) => set('effectiveDate', e.target.value)} />
        <Input label="Expiry date" type="date" value={form.expiryDate} onChange={(e) => set('expiryDate', e.target.value)} error={errors.expiryDate} hint="Leave empty if there's no end date." />
        <Input label="Notice period (days)" inputMode="numeric" value={form.noticePeriodDays} onChange={(e) => set('noticePeriodDays', e.target.value)} error={errors.noticePeriodDays} />
        <Input label="Total value (₹)" inputMode="decimal" value={form.contractValue} onChange={(e) => set('contractValue', e.target.value)} error={errors.contractValue} />
        <label className="flex cursor-pointer items-center gap-2 text-sm sm:col-span-2">
          <input type="checkbox" className="size-4 accent-primary" checked={form.autoRenewal} onChange={(e) => set('autoRenewal', e.target.checked)} />
          Renews automatically unless notice is given
        </label>
      </form>
    </Modal>
  )
}
