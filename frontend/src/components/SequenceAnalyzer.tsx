// src/components/SequenceAnalyzer.tsx — Sequence-level search
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Dna } from 'lucide-react'
import { searchMotif, exportMotif } from '../api/queries'
import type { ExportFormat } from '../api/queries'
import type { MotifSearchParams, MatchMode } from '../api/types'
import { downloadBlob, exportFilename } from '../api/download'
import ResultsToolbar from './ResultsToolbar'
import { useSequenceScoring } from './scoring/useSequenceScoring'
import MotifPresets from './MotifPresets'

const MODE_OPTIONS: { value: MatchMode; label: string }[] = [
  { value: 'contains', label: 'contains' },
  { value: 'starts_with', label: 'starts with' },
  { value: 'ends_with', label: 'ends with' },
  { value: 'regex', label: 'regex' },
]

// Local form state — string-typed text/length fields, mode enums per sequence field.
interface FormState {
  left_arm: string
  left_arm_mode: MatchMode
  left_arm_not: boolean
  right_arm: string
  right_arm_mode: MatchMode
  right_arm_not: boolean
  spacer: string
  spacer_mode: MatchMode
  spacer_not: boolean
  sequence: string
  sequence_mode: MatchMode
  sequence_not: boolean
  min_arm: string
  max_arm: string
  min_spacer: string
  max_spacer: string
  min_total: string
  max_total: string
  min_gc: string
  max_gc: string
}

const EMPTY_FORM: FormState = {
  left_arm: '',
  left_arm_mode: 'contains',
  left_arm_not: false,
  right_arm: '',
  right_arm_mode: 'contains',
  right_arm_not: false,
  spacer: '',
  spacer_mode: 'contains',
  spacer_not: false,
  sequence: '',
  sequence_mode: 'contains',
  sequence_not: false,
  min_arm: '',
  max_arm: '',
  min_spacer: '',
  max_spacer: '',
  min_total: '',
  max_total: '',
  min_gc: '',
  max_gc: '',
}

function numOrUndef(val: string) {
  const n = Number(val)
  return val.trim() !== '' && !isNaN(n) ? n : undefined
}

// True when at least one text field or length/GC input is set.
function hasAnyFilter(f: FormState): boolean {
  return (
    f.left_arm.trim() !== '' ||
    f.right_arm.trim() !== '' ||
    f.spacer.trim() !== '' ||
    f.sequence.trim() !== '' ||
    f.min_arm.trim() !== '' ||
    f.max_arm.trim() !== '' ||
    f.min_spacer.trim() !== '' ||
    f.max_spacer.trim() !== '' ||
    f.min_total.trim() !== '' ||
    f.max_total.trim() !== '' ||
    f.min_gc.trim() !== '' ||
    f.max_gc.trim() !== ''
  )
}

// Build the API params object from form state (empty strings stripped by query layer).
function formToParams(f: FormState): MotifSearchParams {
  return {
    left_arm: f.left_arm.trim() || undefined,
    left_arm_mode: f.left_arm_mode,
    left_arm_not: f.left_arm_not,
    right_arm: f.right_arm.trim() || undefined,
    right_arm_mode: f.right_arm_mode,
    right_arm_not: f.right_arm_not,
    spacer: f.spacer.trim() || undefined,
    spacer_mode: f.spacer_mode,
    spacer_not: f.spacer_not,
    sequence: f.sequence.trim() || undefined,
    sequence_mode: f.sequence_mode,
    sequence_not: f.sequence_not,
    min_arm: numOrUndef(f.min_arm),
    max_arm: numOrUndef(f.max_arm),
    min_spacer: numOrUndef(f.min_spacer),
    max_spacer: numOrUndef(f.max_spacer),
    min_total: numOrUndef(f.min_total),
    max_total: numOrUndef(f.max_total),
    min_gc: numOrUndef(f.min_gc),
    max_gc: numOrUndef(f.max_gc),
  }
}

// Prepopulated example searches — one click fills the form and runs the query.
const EXAMPLES: { label: string; patch: Partial<FormState> }[] = [
  { label: 'GA-rich left arm', patch: { left_arm: 'GAA', left_arm_mode: 'contains' } },
  { label: 'Left arm starts GAAGG', patch: { left_arm: 'GAAGG', left_arm_mode: 'starts_with' } },
  { label: 'Purine arm (regex)', patch: { left_arm: '^[GA]+$', left_arm_mode: 'regex' } },
  { label: 'Long spacer', patch: { min_spacer: '5' } },
]

export default function SequenceAnalyzer() {
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [cursor, setCursor] = useState<number | undefined>()
  const [submitted, setSubmitted] = useState<MotifSearchParams | null>(null)
  const [pageSize, setPageSize] = useState(200)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)

  const { data: searchResults, isLoading, isError } = useQuery({
    queryKey: ['motifSearch', submitted, cursor, pageSize],
    queryFn: () => searchMotif({ ...submitted!, cursor, limit: pageSize }),
    enabled: !!submitted,
  })

  const scoring = useSequenceScoring(searchResults?.items ?? [])

  const setField = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }))

  const handlePageSize = (n: number) => {
    setCursor(undefined)
    setPageSize(n)
  }

  const handleExport = async (fmt: ExportFormat, gz: boolean) => {
    if (!submitted) return
    setExportError(null)
    setExporting(true)
    try {
      const data = await exportMotif(submitted, fmt, gz)
      downloadBlob(data, exportFilename(fmt, gz, 'hdna_motif_export'))
    } catch (e) {
      setExportError(e instanceof Error ? e.message : 'Export failed')
    } finally {
      setExporting(false)
    }
  }

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    if (!hasAnyFilter(form)) return
    setCursor(undefined)
    setSubmitted(formToParams(form))
  }

  const handleClear = () => {
    setForm(EMPTY_FORM)
    setCursor(undefined)
    setSubmitted(null)
  }

  const applyExample = (ex: (typeof EXAMPLES)[number]) => {
    const next = { ...EMPTY_FORM, ...ex.patch }
    setForm(next)
    setCursor(undefined)
    setSubmitted(formToParams(next))
  }

  const inputCls =
    'border border-gray-200 rounded-lg px-3 py-2 text-sm w-full focus:border-indigo-400 focus:outline-none'
  const selectCls =
    'border border-gray-200 rounded-lg px-2 py-2 text-xs text-gray-600 focus:border-indigo-400 focus:outline-none'

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-5">
        <div>
          <h3 className="font-semibold text-gray-700">Sequence Search</h3>
          <p className="text-xs text-gray-400 mt-0.5">
            Find mirror-repeat sites by arm / spacer / full-sequence pattern, length, or GC content
          </p>
        </div>

        {/* Example queries */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Try an example</span>
          {EXAMPLES.map((ex) => (
            <button
              key={ex.label}
              type="button"
              onClick={() => applyExample(ex)}
              className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 shadow-sm transition-all hover:border-indigo-400 hover:bg-indigo-50"
            >
              {ex.label}
            </button>
          ))}
        </div>

        {/* Motif preset picker → fills the Sequence (full) field */}
        <div className="flex items-center gap-2">
          <MotifPresets
            label="Common motifs"
            onPick={(seq, _name, negate) => {
              setField('sequence', seq)
              setField('sequence_mode', 'contains')
              setField('sequence_not', negate)
            }}
          />
          <span className="text-[11px] text-gray-400">inserts into <strong>Sequence (full)</strong> as include / exclude</span>
        </div>

        <form className="space-y-4" onSubmit={handleSearch}>
          {/* Per-field sequence filters: text input + mode select */}
          <div className="space-y-2">
            {([
              { key: 'left_arm', modeKey: 'left_arm_mode', notKey: 'left_arm_not', label: 'Left Arm', mono: true },
              { key: 'spacer', modeKey: 'spacer_mode', notKey: 'spacer_not', label: 'Spacer', mono: true },
              { key: 'right_arm', modeKey: 'right_arm_mode', notKey: 'right_arm_not', label: 'Right Arm', mono: true },
              { key: 'sequence', modeKey: 'sequence_mode', notKey: 'sequence_not', label: 'Sequence (full)', mono: true },
            ] as const).map((f) => (
              <div key={f.key} className="flex items-center gap-2">
                <label className="text-xs font-medium text-gray-500 w-28 flex-shrink-0">{f.label}</label>
                <input
                  className={`${inputCls} font-mono`}
                  placeholder="DNA pattern"
                  value={form[f.key]}
                  onChange={(e) => setField(f.key, e.target.value.toUpperCase())}
                />
                <button
                  type="button"
                  aria-pressed={form[f.notKey]}
                  title="Negate this field — match sites that do NOT satisfy it"
                  onClick={() => setField(f.notKey, !form[f.notKey])}
                  className={`flex-shrink-0 rounded-lg border px-2.5 py-2 text-xs font-semibold transition focus:outline-none ${
                    form[f.notKey]
                      ? 'border-rose-300 bg-rose-50 text-rose-600'
                      : 'border-gray-200 bg-white text-gray-400 hover:border-gray-300 hover:text-gray-600'
                  }`}
                >
                  NOT
                </button>
                <select
                  className={`${selectCls} flex-shrink-0`}
                  value={form[f.modeKey]}
                  onChange={(e) => setField(f.modeKey, e.target.value as MatchMode)}
                >
                  {MODE_OPTIONS.map((m) => (
                    <option key={m.value} value={m.value}>{m.label}</option>
                  ))}
                </select>
              </div>
            ))}
          </div>

          {/* Length & GC ranges */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-gray-500">Arm length (bp)</label>
              <div className="flex gap-2">
                <input type="number" min={1} max={20000} className={inputCls} placeholder="min"
                  value={form.min_arm} onChange={(e) => setField('min_arm', e.target.value)} />
                <input type="number" min={1} max={20000} className={inputCls} placeholder="max"
                  value={form.max_arm} onChange={(e) => setField('max_arm', e.target.value)} />
              </div>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-gray-500">Spacer length (bp)</label>
              <div className="flex gap-2">
                <input type="number" min={0} max={20} className={inputCls} placeholder="min"
                  value={form.min_spacer} onChange={(e) => setField('min_spacer', e.target.value)} />
                <input type="number" min={0} max={20} className={inputCls} placeholder="max"
                  value={form.max_spacer} onChange={(e) => setField('max_spacer', e.target.value)} />
              </div>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-gray-500">Total length (bp)</label>
              <div className="flex gap-2">
                <input type="number" min={1} max={40000} className={inputCls} placeholder="min"
                  value={form.min_total} onChange={(e) => setField('min_total', e.target.value)} />
                <input type="number" min={1} max={40000} className={inputCls} placeholder="max"
                  value={form.max_total} onChange={(e) => setField('max_total', e.target.value)} />
              </div>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-gray-500">GC %</label>
              <div className="flex gap-2">
                <input type="number" min={0} max={100} step={1} className={inputCls} placeholder="min"
                  value={form.min_gc} onChange={(e) => setField('min_gc', e.target.value)} />
                <input type="number" min={0} max={100} step={1} className={inputCls} placeholder="max"
                  value={form.max_gc} onChange={(e) => setField('max_gc', e.target.value)} />
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="submit"
              className="bg-indigo-600 text-white px-6 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
              disabled={isLoading || !hasAnyFilter(form)}
            >
              Search
            </button>
            <button
              type="button"
              onClick={handleClear}
              className="px-4 py-2 rounded-lg text-sm font-medium text-gray-500 border border-gray-200 hover:border-gray-300 hover:text-gray-700 transition"
            >
              Clear
            </button>
          </div>
        </form>
      </div>

      {/* Initial empty state */}
      {!submitted && (
        <div className="bg-white rounded-xl border border-dashed border-gray-200 p-10 flex flex-col items-center text-center gap-2">
          <div className="bg-indigo-50 text-indigo-500 rounded-full p-3">
            <Dna size={22} />
          </div>
          <p className="text-sm font-medium text-gray-600">Enter a filter or pick an example above</p>
          <p className="text-xs text-gray-400 max-w-sm">
            Search mirror-repeat sites by left arm, right arm, spacer, or full sequence — using contains, starts-with, ends-with, or a regular expression, plus length and GC ranges.
          </p>
        </div>
      )}

      {/* Loading */}
      {isLoading && (
        <div className="flex items-center gap-2 text-sm text-gray-500">
          <div className="w-4 h-4 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin flex-shrink-0" />
          Searching sequences&hellip;
        </div>
      )}

      {/* Error */}
      {isError && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 text-sm text-amber-700">
          Search failed &mdash; check your pattern and try again.
        </div>
      )}

      {/* Results */}
      {searchResults && !isLoading && (
        <div className="space-y-3">
          {searchResults.items.length > 0 && (
            <div className="space-y-1.5">
              <ResultsToolbar
                count={searchResults.returned}
                truncated={searchResults.next_cursor != null}
                pageSize={pageSize}
                onPageSizeChange={handlePageSize}
                onExport={handleExport}
                exporting={exporting}
                exportError={exportError}
              />
              <p className="px-1 text-xs text-gray-400">
                <span className="font-medium text-gray-500">Export ALL matching sites</span> — the export downloads the full
                dataset for your filters (every matching row, not just the visible page) and may take a while.
              </p>
            </div>
          )}
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-3">
          <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-500">
            <span>
              <span className="font-semibold text-gray-700">{searchResults.returned.toLocaleString()}</span> results
            </span>
            {submitted?.left_arm && (
              <span className="text-gray-400">left arm <code className="font-mono bg-gray-100 px-1 rounded text-indigo-700">{submitted.left_arm}</code> ({submitted.left_arm_mode})</span>
            )}
            {submitted?.right_arm && (
              <span className="text-gray-400">right arm <code className="font-mono bg-gray-100 px-1 rounded text-indigo-700">{submitted.right_arm}</code> ({submitted.right_arm_mode})</span>
            )}
            {submitted?.spacer && (
              <span className="text-gray-400">spacer <code className="font-mono bg-gray-100 px-1 rounded text-emerald-700">{submitted.spacer}</code> ({submitted.spacer_mode})</span>
            )}
            {submitted?.sequence && (
              <span className="text-gray-400">sequence <code className="font-mono bg-gray-100 px-1 rounded text-gray-700">{submitted.sequence}</code> ({submitted.sequence_mode})</span>
            )}
            {submitted?.min_arm !== undefined && <span className="text-gray-400">arm &ge; {submitted.min_arm} bp</span>}
            {submitted?.max_arm !== undefined && <span className="text-gray-400">arm &le; {submitted.max_arm} bp</span>}
            {submitted?.min_spacer !== undefined && <span className="text-gray-400">spacer &ge; {submitted.min_spacer} bp</span>}
            {submitted?.max_spacer !== undefined && <span className="text-gray-400">spacer &le; {submitted.max_spacer} bp</span>}
            {submitted?.min_total !== undefined && <span className="text-gray-400">total &ge; {submitted.min_total} bp</span>}
            {submitted?.max_total !== undefined && <span className="text-gray-400">total &le; {submitted.max_total} bp</span>}
            {submitted?.min_gc !== undefined && <span className="text-gray-400">GC &ge; {submitted.min_gc}%</span>}
            {submitted?.max_gc !== undefined && <span className="text-gray-400">GC &le; {submitted.max_gc}%</span>}
          </div>

          {searchResults.items.length === 0 ? (
            <p className="text-sm text-gray-400 italic">No results found.</p>
          ) : (
            <>
            {scoring.Panel}
            <div className="overflow-auto max-h-[480px] rounded-xl border border-gray-100 shadow-sm">
              <table className="min-w-full text-xs">
                <thead className="bg-slate-50 sticky top-0 border-b">
                  <tr>
                    {['ID', 'Assembly', 'Seq', 'Start', 'End', 'Left Arm', 'Spacer', 'Right Arm', 'Sequence', 'Arm bp', 'Total bp', 'GA%', 'CT%', 'Mirror %', 'Quality'].map((h) => (
                      <th key={h} className="px-3 py-2 text-left text-gray-500 font-semibold whitespace-nowrap">{h}</th>
                    ))}
                    {scoring.headCells}
                  </tr>
                </thead>
                <tbody>
                  {searchResults.items.map((s) => (
                    <tr key={s.id} className="border-t hover:bg-indigo-50/40">
                      <td className="px-3 py-1.5 text-gray-400 font-mono">{s.id}</td>
                      <td className="px-3 py-1.5 font-mono text-gray-700 whitespace-nowrap">{s.assembly_acc}</td>
                      <td className="px-3 py-1.5 font-mono text-gray-700 max-w-[140px] truncate">{s.seq_id}</td>
                      <td className="px-3 py-1.5 tabular-nums text-right">{s.start.toLocaleString()}</td>
                      <td className="px-3 py-1.5 tabular-nums text-right">{s.end.toLocaleString()}</td>
                      <td className="px-3 py-1.5 font-mono text-indigo-700 whitespace-nowrap" title={s.left_arm ?? ''}>{s.left_arm ?? '—'}</td>
                      <td className="px-3 py-1.5 font-mono text-emerald-700 max-w-[140px] truncate" title={s.spacer_sequence ?? ''}>{s.spacer_sequence ?? '—'}</td>
                      <td className="px-3 py-1.5 font-mono text-indigo-700 whitespace-nowrap" title={s.right_arm ?? ''}>{s.right_arm ?? '—'}</td>
                      <td className="px-3 py-1.5 font-mono text-gray-600 max-w-[220px] truncate" title={s.full_sequence ?? ''}>{s.full_sequence ?? '—'}</td>
                      <td className="px-3 py-1.5 tabular-nums text-center">{s.arm_length}</td>
                      <td className="px-3 py-1.5 tabular-nums text-center">{s.total_length ?? '—'}</td>
                      <td className="px-3 py-1.5 tabular-nums text-center">{Math.round(s.ga_pct)}%</td>
                      <td className="px-3 py-1.5 tabular-nums text-center">{Math.round(s.ct_pct)}%</td>
                      <td className="px-3 py-1.5 tabular-nums text-center">{s.mirror_identity.toFixed(1)}%</td>
                      <td className="px-3 py-1.5">
                        <span
                          className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${
                            s.is_perfect ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'
                          }`}
                        >
                          {s.is_perfect ? 'Perfect' : 'Imperfect'}
                        </span>
                      </td>
                      {scoring.rowCells(s.id)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {scoring.Viz}
            </>
          )}

          {searchResults.next_cursor && (
            <button
              className="text-sm text-indigo-500 hover:underline"
              onClick={() => setCursor(searchResults.next_cursor!)}
            >
              Load more &rarr;
            </button>
          )}
          </div>
        </div>
      )}
    </div>
  )
}
