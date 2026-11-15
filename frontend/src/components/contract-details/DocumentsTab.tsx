import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Download, Eye, FileText, ScanLine, Upload } from 'lucide-react'
import { Badge, Button, Card } from '@/components/ui'
import { errorMessage } from '@/hooks/useAsync'
import { formatDate } from '@/lib/format'
import { downloadDocument } from '@/services/documents'
import type { ContractDetails } from '@/types'

const formatBytes = (b: number) => (b >= 1_048_576 ? `${(b / 1_048_576).toFixed(1)} MB` : `${Math.round(b / 1024)} KB`)

export function DocumentsTab({ data, onPreview }: { data: ContractDetails; onPreview: (documentId: number, page?: number) => void }) {
  return (
    <Card>
      <div className="flex items-center justify-between gap-3 border-b border-border px-5 py-4">
        <div>
          <h3 className="font-semibold">Documents</h3>
          <p className="text-sm text-fg-muted">The original files this analysis is based on.</p>
        </div>
        <Link to={`/upload?contract=${data.contract.id}`}>
          <Button variant="outline" size="sm" leftIcon={<Upload className="size-3.5" />}>
            Upload new version
          </Button>
        </Link>
      </div>
      <ul className="divide-y divide-border">
        {data.documents.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
            <span className="flex size-10 items-center justify-center rounded-lg bg-danger-soft text-danger-soft-fg">
              <FileText className="size-5" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{d.originalFilename}</p>
              <p className="text-xs text-fg-muted">
                {d.pageCount} pages · {formatBytes(d.fileSizeBytes)} · Uploaded {formatDate(d.uploadedAt)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {d.isScanned && (
                <Badge variant="info" title="Scanned pages were read with OCR (optical character recognition)">
                  <ScanLine className="size-3" aria-hidden /> OCR
                </Badge>
              )}
              <Badge variant={d.status === 'completed' ? 'success' : d.status === 'failed' ? 'danger' : 'info'} dot>
                {d.status === 'completed' ? 'Analysed' : d.status === 'failed' ? 'Failed' : 'Processing'}
              </Badge>
              <Button variant="outline" size="sm" leftIcon={<Eye className="size-3.5" />} onClick={() => onPreview(d.id)}>
                View text
              </Button>
              <Button
                variant="ghost"
                size="sm"
                leftIcon={<Download className="size-3.5" />}
                onClick={() => downloadDocument(d.id, d.originalFilename).catch((e) => toast.error(errorMessage(e)))}
              >
                PDF
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}
