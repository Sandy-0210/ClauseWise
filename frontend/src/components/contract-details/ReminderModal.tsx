import { useState, type FormEvent } from 'react'
import { Button, Input, Modal, Select } from '@/components/ui'
import { reminderTypeLabels } from '@/lib/labels'
import type { Priority, ReminderType } from '@/types'

export interface ReminderDraft {
  title: string
  dueDate: string
  reminderType: ReminderType
  priority: Priority
}

interface Props {
  open: boolean
  initial: ReminderDraft
  onClose: () => void
  onCreate: (draft: ReminderDraft) => Promise<void>
}

const todayIso = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** Create a reminder for this contract — opened empty, or pre-filled from a timeline event. */
export function ReminderModal({ open, initial, onClose, onCreate }: Props) {
  const [draft, setDraft] = useState(initial)
  const [errors, setErrors] = useState<{ title?: string; dueDate?: string }>({})
  const [saving, setSaving] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    const errs: typeof errors = {}
    if (!draft.title.trim()) errs.title = 'Give the reminder a title.'
    if (!draft.dueDate) errs.dueDate = 'Pick a date.'
    else if (draft.dueDate < todayIso()) errs.dueDate = 'Pick today or a future date.'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    await onCreate({ ...draft, title: draft.title.trim() })
    setSaving(false)
  }

  return (
    <Modal
      open={open}
      onClose={() => !saving && onClose()}
      title="Add reminder"
      description="It will appear on the Dashboard and the Reminders page."
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" form="add-reminder" loading={saving}>
            Create reminder
          </Button>
        </>
      }
    >
      <form id="add-reminder" onSubmit={submit} noValidate className="space-y-4">
        <Input label="Title" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} error={errors.title} autoFocus />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Input label="Due date" type="date" min={todayIso()} value={draft.dueDate} onChange={(e) => setDraft({ ...draft, dueDate: e.target.value })} error={errors.dueDate} />
          <Select
            label="Type"
            value={draft.reminderType}
            onChange={(e) => setDraft({ ...draft, reminderType: e.target.value as ReminderType })}
            options={Object.entries(reminderTypeLabels).map(([value, label]) => ({ value, label }))}
          />
          <Select
            label="Priority"
            value={draft.priority}
            onChange={(e) => setDraft({ ...draft, priority: e.target.value as Priority })}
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
