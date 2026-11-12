import { useState, type FormEvent } from 'react'
import { Button, Input, Modal, Select } from '@/components/ui'
import { isoDate } from '@/lib/format'
import { reminderTypeLabels } from '@/lib/labels'
import type { ReminderInput } from '@/services/reminders'
import type { Priority, ReminderType } from '@/types'

interface Props {
  open: boolean
  mode: 'create' | 'edit'
  initial: ReminderInput
  /** Contracts to choose from. Leave out to hide the dropdown (e.g. inside a contract's page). */
  contracts?: { id: number; title: string }[]
  onClose: () => void
  onSubmit: (input: ReminderInput) => Promise<void>
}

type Errors = Partial<Record<'title' | 'dueDate', string>>

/**
 * One form for creating AND editing reminders — used by the Reminders page and Contract Details.
 * Render it with a new `key` each time it opens, so it starts from `initial` (no stale values).
 */
export function ReminderFormModal({ open, mode, initial, contracts, onClose, onSubmit }: Props) {
  const [form, setForm] = useState<ReminderInput>(initial)
  const [errors, setErrors] = useState<Errors>({})
  const [saving, setSaving] = useState(false)
  const today = isoDate()

  const set = <K extends keyof ReminderInput>(k: K, v: ReminderInput[K]) => setForm((f) => ({ ...f, [k]: v }))

  async function submit(e: FormEvent) {
    e.preventDefault()
    const errs: Errors = {}
    if (!form.title.trim()) errs.title = 'Give the reminder a title.'
    else if (form.title.length > 200) errs.title = 'Keep it under 200 characters.'
    if (!form.dueDate) errs.dueDate = 'Pick a date.'
    // New reminders must be in the future; an existing overdue one may keep its date while you edit other fields.
    else if (form.dueDate < today && (mode === 'create' || form.dueDate !== initial.dueDate)) errs.dueDate = 'Pick today or a future date.'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    try {
      await onSubmit({ ...form, title: form.title.trim() })
    } finally {
      setSaving(false) // even if saving failed, so the user can try again
    }
  }

  return (
    <Modal
      open={open}
      onClose={() => !saving && onClose()}
      title={mode === 'create' ? 'New reminder' : 'Edit reminder'}
      description={mode === 'create' ? 'It will appear on the Dashboard, here, and on the linked contract.' : undefined}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>Cancel</Button>
          <Button type="submit" form="reminder-form" loading={saving}>
            {mode === 'create' ? 'Create reminder' : 'Save changes'}
          </Button>
        </>
      }
    >
      <form id="reminder-form" onSubmit={submit} noValidate className="space-y-4">
        <Input label="Title" value={form.title} onChange={(e) => set('title', e.target.value)} error={errors.title} placeholder="e.g. Give notice to the landlord" autoFocus />
        {contracts && (
          <Select
            label="Contract"
            value={form.contractId === null ? '' : String(form.contractId)}
            onChange={(e) => set('contractId', e.target.value ? Number(e.target.value) : null)}
            options={[{ value: '', label: 'Not linked to a contract' }, ...contracts.map((c) => ({ value: String(c.id), label: c.title }))]}
          />
        )}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Input label="Due date" type="date" min={mode === 'create' ? today : undefined} value={form.dueDate} onChange={(e) => set('dueDate', e.target.value)} error={errors.dueDate} />
          <Select
            label="Type"
            value={form.reminderType}
            onChange={(e) => set('reminderType', e.target.value as ReminderType)}
            options={Object.entries(reminderTypeLabels).map(([value, label]) => ({ value, label }))}
          />
          <Select
            label="Priority"
            value={form.priority}
            onChange={(e) => set('priority', e.target.value as Priority)}
            options={[
              { value: 'high', label: 'High' },
              { value: 'medium', label: 'Medium' },
              { value: 'low', label: 'Low' },
            ]}
          />
        </div>
      </form>
    </Modal>
  )
}
