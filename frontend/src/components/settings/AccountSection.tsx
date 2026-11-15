import { useState } from 'react'
import toast from 'react-hot-toast'
import { Download, Trash2 } from 'lucide-react'
import { Button, Card, CardContent, CardHeader, Input, Modal } from '@/components/ui'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { errorMessage } from '@/hooks/useAsync'
import { deleteAccount as deleteMyAccount, exportMyData, ValidationError } from '@/services/settings'

export function AccountSection() {
  const user = useCurrentUser()
  const [exporting, setExporting] = useState(false)
  const [open, setOpen] = useState(false)
  const [confirm, setConfirm] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<{ confirm?: string; password?: string; form?: string }>({})
  const [deleting, setDeleting] = useState(false)

  const exportData = async () => {
    setExporting(true)
    try {
      const json = await exportMyData()
      const url = URL.createObjectURL(new Blob([json], { type: 'application/json' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `clausewise-export-${new Date().toISOString().slice(0, 10)}.json`
      a.click()
      URL.revokeObjectURL(url)
      toast.success('Your data was exported')
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setExporting(false)
    }
  }

  const deleteAccount = async () => {
    setDeleting(true)
    try {
      await deleteMyAccount(confirm, password)
      setOpen(false)
      toast.success('Your account and all its data were deleted.', { duration: 6000 })
    } catch (e) {
      setPassword('')
      if (e instanceof ValidationError && (e.field === 'confirm' || e.field === 'password')) setErrors({ [e.field]: e.message })
      else setErrors({ form: e instanceof ValidationError ? e.message : errorMessage(e, 'Could not delete the account.') })
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Export your data" description="Download everything you've stored — contracts, reminders, chats and reports — as a JSON file." />
        <CardContent>
          <Button variant="outline" leftIcon={<Download className="size-4" />} loading={exporting} onClick={exportData}>
            Export my data
          </Button>
        </CardContent>
      </Card>

      {/* "Danger zone": visually separated so destructive actions are never clicked by accident. */}
      <Card className="border-danger/40">
        <CardHeader title="Delete account" description="Permanently deletes your account, every uploaded document, all AI analysis, reminders, chats and reports. This cannot be undone." />
        <CardContent>
          <Button
            variant="danger"
            leftIcon={<Trash2 className="size-4" />}
            onClick={() => {
              setConfirm('')
              setPassword('')
              setErrors({})
              setOpen(true)
            }}
          >
            Delete my account
          </Button>
        </CardContent>
      </Card>

      <Modal
        open={open}
        onClose={() => !deleting && setOpen(false)}
        size="sm"
        title="Delete your account?"
        description="Everything will be removed permanently. Consider exporting your data first."
        footer={
          <>
            <Button variant="outline" onClick={() => setOpen(false)} disabled={deleting}>Cancel</Button>
            {/* Disabled until the email is typed exactly — the "type to confirm" pattern for irreversible actions —
                and the password is given (the API checks it: an unlocked laptop alone can't wipe an account). */}
            <Button variant="danger" loading={deleting} disabled={confirm.trim().toLowerCase() !== user.email.toLowerCase() || !password} onClick={deleteAccount}>
              Delete permanently
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {errors.form && <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-soft-fg">{errors.form}</p>}
          <Input
            label={`Type ${user.email} to confirm`}
            value={confirm}
            onChange={(e) => {
              setConfirm(e.target.value)
              setErrors({})
            }}
            error={errors.confirm}
            autoComplete="off"
            spellCheck={false}
          />
          <Input
            label="Your password"
            type="password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value)
              setErrors({})
            }}
            error={errors.password}
            autoComplete="current-password"
          />
        </div>
      </Modal>
    </div>
  )
}
