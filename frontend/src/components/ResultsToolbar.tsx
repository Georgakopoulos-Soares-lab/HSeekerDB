// src/components/ResultsToolbar.tsx
// Shared toolbar for result tables: result count, page-size selector, and a
// full-result export control (format + optional gzip). Export always streams the
// ENTIRE filtered result set, not just the rows shown on the current page.
import { useState } from 'react'
import { Download, AlertCircle } from 'lucide-react'
import type { ExportFormat } from '../api/queries'

export const PAGE_SIZES = [50, 100, 200, 500, 1000] as const

const FORMATS: { value: ExportFormat; label: string }[] = [
  { value: 'tsv', label: 'TSV' },
  { value: 'bed', label: 'BED3' },
  { value: 'bed6', label: 'BED6' },
  { value: 'fasta', label: 'FASTA' },
  { value: 'gff3', label: 'GFF3' },
]

interface Props {
  /** number of rows currently shown */
  count: number
  /** true when more rows exist beyond the current page */
  truncated?: boolean
  pageSize: number
  onPageSizeChange: (n: number) => void
  /** Full-result export. Resolve when the download has started/finished. */
  onExport: (fmt: ExportFormat, gz: boolean) => Promise<void> | void
  exporting?: boolean
  exportError?: string | null
}

export default function ResultsToolbar({
  count,
  truncated,
  pageSize,
  onPageSizeChange,
  onExport,
  exporting = false,
  exportError,
}: Props) {
  const [fmt, setFmt] = useState<ExportFormat>('tsv')
  const [gz, setGz] = useState(false)

  const selectCls =
    'border border-gray-200 rounded-lg px-2 py-1.5 text-xs bg-white focus:border-indigo-400 focus:outline-none'

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm px-4 py-3 flex flex-wrap items-center gap-x-5 gap-y-3">
      <p className="text-xs text-gray-500">
        <span className="font-semibold text-gray-700 tabular-nums">{count.toLocaleString()}</span> rows shown
        {truncated && <span className="text-amber-600"> · more available — increase page size or export</span>}
      </p>

      <label className="flex items-center gap-1.5 text-xs text-gray-500">
        <span className="font-medium">Rows per page</span>
        <select
          className={selectCls}
          value={pageSize}
          onChange={(e) => onPageSizeChange(Number(e.target.value))}
        >
          {PAGE_SIZES.map((n) => (
            <option key={n} value={n}>{n}</option>
          ))}
        </select>
      </label>

      <div className="ml-auto flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-gray-400">Export all results</span>
        <select
          className={selectCls}
          value={fmt}
          onChange={(e) => setFmt(e.target.value as ExportFormat)}
          aria-label="Export format"
        >
          {FORMATS.map((f) => (
            <option key={f.value} value={f.value}>{f.label}</option>
          ))}
        </select>
        <label className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer select-none">
          <input type="checkbox" checked={gz} onChange={(e) => setGz(e.target.checked)} className="rounded text-indigo-600" />
          gzip
        </label>
        <button
          type="button"
          onClick={() => onExport(fmt, gz)}
          disabled={exporting}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {exporting ? (
            <>
              <span className="w-3.5 h-3.5 border-2 border-white/40 border-t-white rounded-full animate-spin" />
              Exporting…
            </>
          ) : (
            <>
              <Download size={13} />
              Export
            </>
          )}
        </button>
      </div>

      {exportError && (
        <div className="w-full flex items-center gap-1.5 text-xs text-red-600">
          <AlertCircle size={13} /> {exportError}
        </div>
      )}
    </div>
  )
}
