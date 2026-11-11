/**
 * Client-side PDF checks — run BEFORE uploading, for instant feedback.
 * The backend repeats every check (Phase 4): a browser can be bypassed, a server can't.
 *
 * How it works: a PDF is mostly readable text ("%PDF-1.7 ... /Type /Page ... /Font ..."),
 * so we read the raw bytes and look for well-known markers.
 */

export const MAX_FILE_BYTES = 20 * 1024 * 1024 // 20 MB (NFR / FR-2.2)

export interface PdfInspection {
  /** File starts with the PDF "magic bytes" %PDF- (the real type, whatever the extension says). */
  isPdf: boolean
  /** Has an /Encrypt dictionary → password-protected; we can't read its text. */
  encrypted: boolean
  /** No /Font objects → pages are probably images (a scan) → OCR will be needed. */
  likelyScanned: boolean
  /** Number of page objects found (estimate). 0 usually means a damaged file. */
  pageCount: number
  /** SHA-256 fingerprint of the bytes — identical files have identical hashes (duplicate check). */
  sha256: string
}

/** Read a File's bytes. `file.arrayBuffer()` is the modern API; FileReader is the fallback. */
async function readBytes(file: Blob): Promise<ArrayBuffer> {
  if (typeof file.arrayBuffer === 'function') return file.arrayBuffer()
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as ArrayBuffer)
    reader.onerror = () => reject(reader.error)
    reader.readAsArrayBuffer(file)
  })
}

async function sha256Hex(buffer: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', buffer)
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

export async function inspectPdf(file: File): Promise<PdfInspection> {
  const buffer = await readBytes(file)
  const bytes = new Uint8Array(buffer)
  // "latin1" maps every byte to one character, so binary data can be searched like text.
  const text = new TextDecoder('latin1').decode(bytes)
  const isPdf = text.startsWith('%PDF-')
  // `/Type /Page` but not `/Type /Pages` (the parent list). \b and the negative look-ahead do that.
  const pageCount = isPdf ? (text.match(/\/Type\s*\/Page(?!s)\b/g) ?? []).length : 0
  return {
    isPdf,
    encrypted: isPdf && /\/Encrypt\b/.test(text),
    likelyScanned: isPdf && pageCount > 0 && !/\/Font\b/.test(text),
    pageCount,
    sha256: await sha256Hex(buffer),
  }
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(1)} MB`
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`
  return `${bytes} B`
}

/** "office_lease-2026_final.pdf" → "Office lease 2026 final" (a starting title the user can edit). */
export function titleFromFilename(name: string): string {
  const base = name.replace(/\.pdf$/i, '').replace(/[_\-.]+/g, ' ').replace(/\s+/g, ' ').trim()
  return base ? base[0]!.toUpperCase() + base.slice(1) : 'Untitled contract'
}
