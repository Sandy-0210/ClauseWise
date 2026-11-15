import { useEffect } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Brain, FileSearch, Layers, Lock, ScanText, ShieldCheck, Upload } from 'lucide-react'
import { Button, Card, CardContent, CardHeader, PageHeader } from '@/components/ui'
import { Dropzone } from '@/components/upload/Dropzone'
import { UploadItemCard } from '@/components/upload/UploadItemCard'
import { useAsync } from '@/hooks/useAsync'
import { MAX_FILES, useUploadQueue } from '@/hooks/useUploadQueue'
import { listAttachableContracts } from '@/services/documents'

/** Plain-English version of the processing pipeline (what the backend will do in Phases 4–6). */
const steps = [
  { icon: ScanText, title: 'Read the text', body: 'We pull the text out of every page and keep page numbers. Scanned pages are read with OCR.' },
  { icon: Layers, title: 'Split into passages', body: 'Long contracts are cut into small overlapping pieces so the AI can find the right part quickly.' },
  { icon: FileSearch, title: 'Index for search', body: 'Each passage gets an “embedding” — numbers describing its meaning — so you can search by meaning, not just words.' },
  { icon: Brain, title: 'Analyse', body: 'The AI writes a summary, finds clauses, dates and payments, and flags potential risks — each with a page reference.' },
]

export function UploadPage() {
  const [params] = useSearchParams()
  const contracts = useAsync(listAttachableContracts).data ?? []
  // /upload?contract=101 (from a contract's Documents tab) pre-selects "new version of" that contract.
  const requested = Number(params.get('contract'))
  const target = contracts.find((c) => c.id === requested) ?? null

  const { items, addFiles, updateMeta, start, uploadAll, cancel, remove, retry, clearFinished } = useUploadQueue(target?.id ?? null)

  const ready = items.filter((i) => i.status === 'ready').length
  const uploading = items.some((i) => i.status === 'uploading')
  const finished = items.filter((i) => i.status === 'completed' || i.status === 'invalid').length

  // Warn before closing the tab mid-upload (the bytes would be lost). Processing is safe: it runs on the server.
  useEffect(() => {
    if (!uploading) return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = '' // required by some browsers to show the "Leave site?" prompt
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [uploading])

  return (
    <>
      <PageHeader title="Upload contracts" description="Add PDF contracts and ClauseWise will read, organise, and analyse them for you." />

      {target && (
        <div className="mb-4 rounded-xl border border-primary/30 bg-primary-soft/50 px-4 py-3 text-sm text-fg">
          Adding a new version to <Link to={`/contracts/${target.id}`} className="font-medium text-primary hover:underline">{target.title}</Link>. You can change this per file.
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Dropzone onFiles={addFiles} compact={items.length > 0} disabled={items.length >= MAX_FILES} />

          {items.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-fg-muted">
                {items.length} file{items.length > 1 ? 's' : ''} · {ready} ready to upload
              </p>
              <div className="flex gap-2">
                {finished > 0 && (
                  <Button variant="ghost" size="sm" onClick={clearFinished}>
                    Clear finished
                  </Button>
                )}
                <Button size="sm" leftIcon={<Upload className="size-3.5" />} disabled={ready === 0} onClick={uploadAll}>
                  {ready > 1 ? `Upload all ${ready}` : 'Upload'}
                </Button>
              </div>
            </div>
          )}

          <div className="space-y-3">
            <AnimatePresence initial={false}>
              {items.map((item) => (
                <motion.div key={item.id} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.98 }} transition={{ duration: 0.18 }}>
                  <UploadItemCard
                    item={item}
                    contracts={contracts}
                    onMeta={(patch) => updateMeta(item.id, patch)}
                    onUpload={() => start(item.id)}
                    onCancel={() => cancel(item.id)}
                    onRemove={() => remove(item.id)}
                    onRetry={() => retry(item.id)}
                  />
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="What happens after upload" />
            <CardContent className="pt-4">
              <ol className="space-y-4">
                {steps.map((s, i) => (
                  <li key={s.title} className="flex gap-3">
                    <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary-soft-fg">
                      <s.icon className="size-4" aria-hidden />
                    </span>
                    <div>
                      <p className="text-sm font-medium">
                        {i + 1}. {s.title}
                      </p>
                      <p className="mt-0.5 text-sm text-fg-muted">{s.body}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="space-y-3 text-sm">
              <p className="flex gap-2.5">
                <ShieldCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
                <span className="text-fg-muted">
                  <span className="font-medium text-fg">Checked before upload.</span> We verify each file really is a PDF (by its contents), under 20 MB, and not password-protected.
                </span>
              </p>
              <p className="flex gap-2.5">
                <Lock className="mt-0.5 size-4 shrink-0 text-fg-subtle" aria-hidden />
                <span className="text-fg-muted">
                  <span className="font-medium text-fg">Private to you.</span> Your contracts are only visible to your account, and you can delete them — with all AI results — at any time.
                </span>
              </p>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  )
}
