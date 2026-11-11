/**
 * Build a CSV file and make the browser download it — no server needed.
 * Cells containing commas, quotes, or line breaks are wrapped in quotes (CSV rule),
 * and cells starting with = + - @ get a leading apostrophe so spreadsheet apps
 * don't run them as formulas (a security issue called "CSV injection").
 */
export function downloadCsv(filename: string, header: string[], rows: (string | number | null)[][]) {
  const escape = (value: string | number | null) => {
    let s = value === null ? '' : String(value)
    if (/^[=+\-@]/.test(s)) s = `'${s}`
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const csv = [header, ...rows].map((r) => r.map(escape).join(',')).join('\r\n')
  // A leading byte-order mark (U+FEFF) makes Excel read ₹ and other Unicode correctly.
  const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}
