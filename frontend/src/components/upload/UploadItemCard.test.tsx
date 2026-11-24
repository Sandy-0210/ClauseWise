/**
 * Step 8.4 — one file in the upload queue. What it shows depends only on its status, so each status is drawn here:
 * the details form, the upload bar, the four server stages (done / active / failed / waiting), and the messages.
 */
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { UploadItem } from '@/hooks/useUploadQueue'
import type { ProcessingStatus } from '@/services/documents'
import { UploadItemCard } from './UploadItemCard'

const INSPECTION = { isPdf: true, encrypted: false, likelyScanned: false, pageCount: 3, sha256: 'ab'.repeat(32) }

function item(extra: Partial<UploadItem> = {}): UploadItem {
  return {
    id: 'f1', file: new File(['%PDF-1.7'], 'lease.pdf', { type: 'application/pdf' }), status: 'ready', error: null, warning: null,
    inspection: INSPECTION, meta: { title: 'Lease', contractType: 'rental', counterparty: '', existingContractId: null },
    uploadProgress: 0, processing: null, ...extra,
  }
}

const processing = (extra: Partial<ProcessingStatus>): ProcessingStatus => ({ documentId: 8, contractId: 9, stage: 'extracting', progress: 10, errorMessage: null, ...extra })

function show(it: UploadItem, contracts = [{ id: 4, title: 'Old lease' }]) {
  const on = { onMeta: vi.fn(), onUpload: vi.fn(), onCancel: vi.fn(), onRemove: vi.fn(), onRetry: vi.fn() }
  render(<MemoryRouter><UploadItemCard item={it} contracts={contracts} {...on} /></MemoryRouter>)
  return on
}

/** Each stage's name and what a screen reader hears about it, e.g. "Reading text — done". */
const stages = () => within(screen.getByRole('list')).getAllByRole('listitem').map((li) => li.textContent)

describe('before uploading', () => {
  it('a ready file shows its details form; Upload sends it', async () => {
    const on = show(item())
    const user = userEvent.setup()
    expect(screen.getByText(/3 pages/)).toBeTruthy()
    expect(screen.getByText('Ready')).toBeTruthy()
    await user.type(screen.getByLabelText('Other party (optional)'), 'P')
    expect(on.onMeta).toHaveBeenLastCalledWith({ counterparty: 'P' })
    await user.click(screen.getByRole('button', { name: 'Upload this file' }))
    expect(on.onUpload).toHaveBeenCalledOnce()
  })

  it('"add to an existing contract" hides the new-contract fields', async () => {
    const on = show(item())
    await userEvent.setup().selectOptions(screen.getByLabelText('Add to'), 'New version of: Old lease')
    expect(on.onMeta).toHaveBeenLastCalledWith({ existingContractId: 4 })

    const shown = item({ meta: { title: 'Lease', contractType: 'rental', counterparty: '', existingContractId: 4 } })
    show(shown)
    expect(screen.getAllByLabelText('Contract title')).toHaveLength(1) // only the first card still has it
  })

  it('a scanned PDF is labelled for OCR', () => {
    show(item({ inspection: { ...INSPECTION, likelyScanned: true } }))
    expect(screen.getByText('Scanned · OCR')).toBeTruthy()
  })

  it('a refused file shows why, has no form, and can be removed', async () => {
    const on = show(item({ status: 'invalid', error: 'This file is not a PDF.' }))
    expect(screen.getByRole('alert').textContent).toContain('This file is not a PDF.')
    expect(screen.queryByRole('button', { name: 'Upload this file' })).toBeNull()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Remove lease.pdf' }))
    expect(on.onRemove).toHaveBeenCalledOnce()
  })

  it('an exact copy of an earlier upload links to that contract', () => {
    show(item({ warning: { message: 'You uploaded this exact file before.', contractId: 6 } }))
    expect(screen.getByRole('link', { name: 'Open that contract' }).getAttribute('href')).toBe('/contracts/6')
  })
})

describe('uploading and processing', () => {
  it('while uploading: the progress bar, Cancel, and no Remove button', async () => {
    const on = show(item({ status: 'uploading', uploadProgress: 45 }))
    expect(screen.getByRole('progressbar', { name: 'Upload progress' }).getAttribute('aria-valuenow')).toBe('45')
    expect(screen.getByText('45%')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Remove lease.pdf' })).toBeNull()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Cancel' }))
    expect(on.onCancel).toHaveBeenCalledOnce()
  })

  it('on the server: earlier stages done, the current one active, the rest waiting', () => {
    show(item({ status: 'processing', processing: processing({ stage: 'embedding', progress: 60 }) }))
    expect(stages()).toEqual(['Reading text — done', 'Splitting into passages — done', 'Indexing for search — active', 'AI analysis — waiting'])
    expect(screen.getByRole('progressbar', { name: 'Processing progress' }).getAttribute('aria-valuenow')).toBe('60')
    expect(screen.getByRole('link', { name: /Open contract/ }).getAttribute('href')).toBe('/contracts/9')
  })

  it('a scanned file says the first stage uses OCR', () => {
    show(item({ status: 'processing', inspection: { ...INSPECTION, likelyScanned: true }, processing: processing({ stage: 'extracting' }) }))
    expect(stages()[0]).toBe('Reading text (OCR) — active')
  })

  it('a failure marks the stage it stopped at, shows the reason, and offers Try again', async () => {
    const on = show(item({ status: 'failed', error: 'The text could not be split.', processing: processing({ stage: 'failed', failedAt: 'chunking', progress: 30 }) }))
    expect(stages()).toEqual(['Reading text — done', 'Splitting into passages — failed', 'Indexing for search — waiting', 'AI analysis — waiting'])
    expect(screen.getByRole('alert').textContent).toContain('The text could not be split.')
    expect(screen.queryByRole('link', { name: /Open contract|View analysis/ })).toBeNull()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Try again' }))
    expect(on.onRetry).toHaveBeenCalledOnce()
  })

  it('finished: every stage done, a link to the analysis, and any note shown', () => {
    show(item({ status: 'completed', processing: processing({ stage: 'completed', progress: 100, note: 'The AI analysis could not be completed.' }) }))
    expect(stages().every((s) => s?.endsWith('— done'))).toBe(true)
    expect(screen.getByText('Analysed')).toBeTruthy()
    expect(screen.getByRole('status').textContent).toContain('The AI analysis could not be completed.')
    expect(screen.getByRole('link', { name: /View analysis/ }).getAttribute('href')).toBe('/contracts/9')
  })
})
