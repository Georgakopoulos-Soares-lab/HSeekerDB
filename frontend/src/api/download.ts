// src/api/download.ts — browser file-download helpers for streamed exports
import type { ExportFormat } from './queries'

const EXT: Record<ExportFormat, string> = {
  tsv: 'tsv',
  bed: 'bed',
  bed6: 'bed',
  fasta: 'fa',
  gff3: 'gff3',
}

export function exportFilename(fmt: ExportFormat, gz: boolean, prefix = 'hdna_export'): string {
  return `${prefix}.${EXT[fmt]}${gz ? '.gz' : ''}`
}

/** Save a Blob to disk via a transient object URL. */
export function downloadBlob(data: Blob, filename: string): void {
  const url = URL.createObjectURL(data)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
