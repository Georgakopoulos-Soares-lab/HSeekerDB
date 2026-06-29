// src/components/AdvancedSearch.tsx — F6: Multi-field Advanced Search
import { useState, useEffect } from 'react'
import type { ReactNode, KeyboardEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Search as SearchIcon, SearchX, X, Download, HelpCircle, ChevronDown } from 'lucide-react'
import { advancedSearch, exportAdvanced, autocompleteAssemblies, autocompleteChromosomes, fetchTaxonomyValues } from '../api/queries'
import type { ExportFormat } from '../api/queries'
import { downloadBlob, exportFilename } from '../api/download'
import type { AdvancedSearchRequest, PaginatedSites, TaxonomyFilter, TaxRank } from '../api/types'
import { TAX_RANKS } from '../api/types'
import MotifPresets from './MotifPresets'
import ResultsToolbar from './ResultsToolbar'
import { useSequenceScoring } from './scoring/useSequenceScoring'

const emptyForm = (): AdvancedSearchRequest => ({})

// Export-format descriptions for the Export panel (ported from DataExport).
const EXPORT_FORMATS: { value: ExportFormat; label: string; desc: string }[] = [
  { value: 'tsv',   label: 'TSV',   desc: 'Full table with all fields — import into Excel, R, or Python' },
  { value: 'bed',   label: 'BED3',  desc: 'chr, start, end — compatible with IGV, UCSC Genome Browser, BEDTools' },
  { value: 'bed6',  label: 'BED6',  desc: 'BED3 + name, score (arm length), strand — for track visualization' },
  { value: 'fasta', label: 'FASTA', desc: 'Arm sequences as FASTA records — for MEME, BLAST, motif analysis' },
  { value: 'gff3',  label: 'GFF3',  desc: 'Genome annotation format — compatible with IGV, Galaxy, JBrowse' },
]

// Prepopulated example queries — one click fills the form and runs the search.
const EXAMPLES: { label: string; hint: string; form: AdvancedSearchRequest }[] = [
  { label: 'High-purine arms', hint: 'GA ≥ 90%', form: { min_ga_pct: 90 } },
  { label: 'High-pyrimidine arms', hint: 'CT ≥ 90%', form: { min_ct_pct: 90 } },
  { label: 'Long-arm repeats', hint: 'arm ≥ 50 bp', form: { min_arm_length: 50 } },
  { label: 'Zero-spacer repeats', hint: 'spacer = 0 bp', form: { max_spacer_length: 0 } },
  { label: 'Perfect repeats', hint: 'is_perfect', form: { is_perfect: true } },
  { label: 'GAAGAA arm motif', hint: 'arm contains GAAGAA', form: { arm_contains: 'GAAGAA' } },
]

// Human-readable labels for the active-filter chip bar.
const FILTER_LABELS: Record<string, string> = {
  assembly_acc: 'Assembly', seq_id: 'Sequence',
  assembly_accs: 'Assembly (any of)', seq_ids: 'Sequence (any of)',
  assembly_accs_not: 'Assembly (NOT)', seq_ids_not: 'Sequence (NOT)',
  arm_contains_not: 'Arm does NOT contain',
  is_perfect: 'Perfect',
  start: 'Start ≥', end: 'End ≤',
  min_arm_length: 'Arm ≥', max_arm_length: 'Arm ≤',
  min_spacer_length: 'Spacer ≥', max_spacer_length: 'Spacer ≤',
  min_ga_pct: 'GA% ≥', max_ga_pct: 'GA% ≤',
  min_ct_pct: 'CT% ≥', max_ct_pct: 'CT% ≤',
  min_mirror_identity: 'Identity ≥', max_mirror_identity: 'Identity ≤',
  min_total_length: 'Total ≥', max_total_length: 'Total ≤',
  arm_contains: 'Arm contains',
  spacer_contains: 'Spacer contains', sequence_contains: 'Sequence contains',
  spacer_contains_not: 'Spacer does NOT contain', sequence_contains_not: 'Sequence does NOT contain',
}

// Keys held in `form` that are NOT shown as standalone chips (folded elsewhere).
const HIDDEN_CHIP_KEYS = new Set([
  'arm_contains_not', 'spacer_contains_not', 'sequence_contains_not', 'taxonomy',
])

function chipValue(key: string, value: unknown): string {
  if (key === 'is_perfect') return value ? 'Perfect' : 'Imperfect'
  if (Array.isArray(value)) return value.join(' OR ')
  if (key.endsWith('_pct') || key.endsWith('_identity')) return `${value}%`
  if (key === 'start' || key === 'end') return Number(value).toLocaleString()
  return String(value)
}

const inputCls =
  'border border-gray-200 rounded-lg px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none focus:ring-1 focus:ring-indigo-200'

// A debounced-value hook (no new deps — plain setTimeout).
function useDebounced<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return debounced
}

type AsmSuggestion = { accession: string; organism_name: string | null }

// Chip input with an autocomplete dropdown. Suggestions are supplied by the
// parent via `fetchSuggestions(draft)`, which returns a list of items; each
// item exposes a `value` (the chip text) and `label` (display text). Pressing
// Enter/comma adds the raw typed value (fallback behavior); clicking a
// suggestion adds its value. Accent color is themeable (indigo include / rose
// exclude).
function AutocompleteChipInput({
  values,
  onChange,
  placeholder,
  accent = 'indigo',
  suggestions,
  onDraftChange,
}: {
  values: string[]
  onChange: (next: string[]) => void
  placeholder?: string
  accent?: 'indigo' | 'rose'
  // Suggestion list for the current draft: { value, label }.
  suggestions?: { value: string; label: string }[]
  // Notifies the parent of the current draft so it can drive the query.
  onDraftChange?: (draft: string) => void
}) {
  const [draft, setDraft] = useState('')
  const [open, setOpen] = useState(false)

  const ring =
    accent === 'rose'
      ? 'focus-within:border-rose-400 focus-within:ring-rose-200'
      : 'focus-within:border-indigo-400 focus-within:ring-indigo-200'
  const chip =
    accent === 'rose'
      ? 'bg-rose-50 border-rose-100 text-rose-700'
      : 'bg-indigo-50 border-indigo-100 text-indigo-700'
  const chipBtn =
    accent === 'rose' ? 'text-rose-400 hover:text-rose-700' : 'text-indigo-400 hover:text-indigo-700'

  const setDraftAll = (v: string) => {
    setDraft(v)
    onDraftChange?.(v)
  }

  const add = (raw: string) => {
    const v = raw.trim()
    if (!v) return
    if (!values.includes(v)) onChange([...values, v])
    setDraftAll('')
    setOpen(false)
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault()
      add(draft)
    } else if (e.key === 'Escape') {
      setOpen(false)
    } else if (e.key === 'Backspace' && draft === '' && values.length > 0) {
      onChange(values.slice(0, -1))
    }
  }

  // Hide suggestions that are already selected.
  const visible = (suggestions ?? []).filter((s) => !values.includes(s.value))
  const showDropdown = open && draft.trim().length > 0 && visible.length > 0

  return (
    <div className="relative">
      <div className={`flex flex-wrap items-center gap-1.5 border border-gray-200 rounded-lg px-2 py-1.5 focus-within:ring-1 ${ring}`}>
        {values.map((v) => (
          <span key={v} className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-mono ${chip}`}>
            {v}
            <button type="button" onClick={() => onChange(values.filter((x) => x !== v))} className={chipBtn}>
              <X size={11} />
            </button>
          </span>
        ))}
        <input
          className="flex-1 min-w-[8ch] bg-transparent font-mono text-xs px-1 py-0.5 focus:outline-none"
          placeholder={values.length === 0 ? placeholder : 'Add another…'}
          value={draft}
          onChange={(e) => {
            setDraftAll(e.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={handleKeyDown}
          // Delay so a suggestion click registers before blur closes/adds.
          onBlur={() => {
            setTimeout(() => {
              add(draft)
              setOpen(false)
            }, 150)
          }}
        />
      </div>
      {showDropdown && (
        <ul className="absolute left-0 right-0 top-full mt-1 z-10 max-h-60 overflow-auto rounded-lg border border-gray-200 bg-white shadow-lg">
          {visible.map((s) => (
            <li key={s.value}>
              <button
                type="button"
                // onMouseDown so it fires before the input's onBlur.
                onMouseDown={(e) => {
                  e.preventDefault()
                  add(s.value)
                }}
                className="w-full text-left px-3 py-1.5 text-xs hover:bg-indigo-50"
              >
                {s.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// A small (?) icon revealing help text on hover (native title tooltip).
function InfoTip({ text }: { text: string }) {
  return (
    <span title={text} aria-label={text} className="inline-flex cursor-help text-gray-300 hover:text-indigo-500 align-middle">
      <HelpCircle size={12} />
    </span>
  )
}

function Field({ label, hint, tip, children }: { label: string; hint?: string; tip?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 min-w-0">
      <label className="flex items-center gap-1 text-[11px] font-medium text-gray-500 uppercase tracking-wide">
        {label}
        {tip && <InfoTip text={tip} />}
      </label>
      {children}
      {hint && <span className="text-[10px] text-gray-400">{hint}</span>}
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="space-y-2.5">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-indigo-500/80">{title}</h3>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">{children}</div>
    </div>
  )
}

const RANK_LABEL: Record<TaxRank, string> = {
  domain: 'Domain', kingdom: 'Kingdom', phylum: 'Phylum', class: 'Class',
  order: 'Order', family: 'Family', genus: 'Genus', species: 'Species',
}

// Add include/exclude taxonomic constraints (each joins assembly_metadata).
function TaxonomyFilters({
  value, onChange,
}: { value: TaxonomyFilter[]; onChange: (f: TaxonomyFilter[]) => void }) {
  const [rank, setRank] = useState<TaxRank>('genus')
  const [val, setVal] = useState('')
  const [negate, setNegate] = useState(false)
  // Type-ahead: high-cardinality ranks (genus/species) can't fit in a dropdown,
  // so query the backend by the typed prefix and offer matches via a datalist.
  const q = useDebounced(val, 200)
  const { data: values } = useQuery({
    queryKey: ['taxValuesAdv', rank, q],
    queryFn: () => fetchTaxonomyValues(rank, q, {}, 50),
  })
  const listId = `tax-${rank}`

  const add = () => {
    if (!val) return
    // Replace any existing constraint on the same rank+value.
    const next = value.filter((f) => !(f.rank === rank && f.value === val))
    onChange([...next, { rank, value: val, negate }])
    setVal('')
  }

  return (
    <div className="space-y-2.5">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-indigo-500/80">
        Taxonomy <span className="text-gray-400 normal-case font-normal">— filter sites by the assembly's lineage</span>
      </h3>
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-[11px] font-medium text-gray-500 uppercase tracking-wide">
          Rank
          <select className={`${inputCls} bg-white`} value={rank}
            onChange={(e) => { setRank(e.target.value as TaxRank); setVal('') }}>
            {TAX_RANKS.map((r) => <option key={r} value={r}>{RANK_LABEL[r]}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] font-medium text-gray-500 uppercase tracking-wide flex-1 min-w-[12rem]">
          Value
          <input
            className={`${inputCls} bg-white`}
            placeholder={`Type a ${RANK_LABEL[rank].toLowerCase()}…`}
            value={val}
            list={listId}
            onChange={(e) => setVal(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }}
          />
          <datalist id={listId}>
            {(values ?? []).map((v) => <option key={v} value={v} />)}
          </datalist>
        </label>
        <div className="flex rounded-lg border border-gray-200 overflow-hidden text-xs font-semibold">
          {([['inc', 'Include'], ['exc', 'Exclude']] as const).map(([k, lbl]) => {
            const on = (k === 'exc') === negate
            return (
              <button key={k} type="button" onClick={() => setNegate(k === 'exc')}
                className={`px-3 py-2 transition ${
                  on ? (k === 'exc' ? 'bg-rose-600 text-white' : 'bg-indigo-600 text-white') : 'bg-white text-gray-500'
                }`}>{lbl}</button>
            )
          })}
        </div>
        <button type="button" onClick={add} disabled={!val}
          className="rounded-lg bg-indigo-600 text-white px-4 py-2 text-sm font-medium hover:bg-indigo-700 disabled:opacity-40">
          Add
        </button>
      </div>
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {value.map((f, i) => (
            <span key={`${f.rank}-${f.value}-${i}`}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs ${
                f.negate ? 'bg-rose-50 border-rose-200 text-rose-700' : 'bg-indigo-50 border-indigo-100 text-indigo-700'
              }`}>
              <span className="font-medium">{RANK_LABEL[f.rank]}</span>
              <span>{f.negate ? '≠' : '='}</span>
              <span className="italic">{f.value}</span>
              <button type="button" onClick={() => onChange(value.filter((_, j) => j !== i))}
                className="hover:opacity-70"><X size={11} /></button>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export default function AdvancedSearch() {
  const [form, setForm] = useState<AdvancedSearchRequest>(emptyForm())
  // OR-chained chip lists, kept in dedicated state and merged into the request.
  const [assemblyAccs, setAssemblyAccs] = useState<string[]>([])
  const [seqIds, setSeqIds] = useState<string[]>([])
  // Exclude (NOT) chip lists.
  const [assemblyAccsNot, setAssemblyAccsNot] = useState<string[]>([])
  const [seqIdsNot, setSeqIdsNot] = useState<string[]>([])
  // NOT toggle for the arm_contains substring filter.
  const [armContainsNot, setArmContainsNot] = useState(false)

  // Drafts that drive the four autocomplete dropdowns.
  const [asmIncDraft, setAsmIncDraft] = useState('')
  const [asmExcDraft, setAsmExcDraft] = useState('')
  const [chrIncDraft, setChrIncDraft] = useState('')
  const [chrExcDraft, setChrExcDraft] = useState('')

  const [lastReq, setLastReq] = useState<AdvancedSearchRequest | null>(null)
  const [result, setResult] = useState<PaginatedSites | null>(null)
  const [pageSize, setPageSize] = useState(200)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [exportFmt, setExportFmt] = useState<ExportFormat>('tsv')
  const [exportGz, setExportGz] = useState(false)

  const mutation = useMutation({
    mutationFn: advancedSearch,
    onSuccess: (data) => setResult(data),
  })

  const scoring = useSequenceScoring(result?.items ?? [])

  // --- Autocomplete queries (debounced drafts) ---
  const asmIncQ = useDebounced(asmIncDraft, 250)
  const asmExcQ = useDebounced(asmExcDraft, 250)
  const chrIncQ = useDebounced(chrIncDraft, 250)
  const chrExcQ = useDebounced(chrExcDraft, 250)

  const fmtAsm = (a: AsmSuggestion) =>
    a.organism_name ? `${a.accession} — ${a.organism_name}` : a.accession

  // Assembly accession autocomplete — matches accession OR organism name.
  const asmIncAuto = useQuery({
    queryKey: ['asmAuto', asmIncQ],
    enabled: asmIncQ.length >= 2,
    queryFn: () => autocompleteAssemblies(asmIncQ),
  })
  const asmExcAuto = useQuery({
    queryKey: ['asmAuto', asmExcQ],
    enabled: asmExcQ.length >= 2,
    queryFn: () => autocompleteAssemblies(asmExcQ),
  })

  // Chromosome autocomplete — scoped to the INCLUDED assembly accessions.
  const chrIncAuto = useQuery({
    queryKey: ['chrAuto', assemblyAccs, chrIncQ],
    enabled: assemblyAccs.length > 0,
    queryFn: () => autocompleteChromosomes(assemblyAccs, chrIncQ),
  })
  const chrExcAuto = useQuery({
    queryKey: ['chrAuto', assemblyAccs, chrExcQ],
    enabled: assemblyAccs.length > 0,
    queryFn: () => autocompleteChromosomes(assemblyAccs, chrExcQ),
  })

  const asmSuggestions = (rows: AsmSuggestion[] | undefined) =>
    (rows ?? []).map((a) => ({ value: a.accession, label: fmtAsm(a) }))
  const chrSuggestions = (rows: string[] | undefined) =>
    (rows ?? []).map((s) => ({ value: s, label: s }))

  const set = <K extends keyof AdvancedSearchRequest>(k: K, v: AdvancedSearchRequest[K]) =>
    setForm((f) => ({ ...f, [k]: (v as unknown) === '' ? undefined : v }))

  // Taxonomy constraint list (stored on the form; undefined when empty).
  const taxonomy = form.taxonomy ?? []
  const setTaxonomy = (f: TaxonomyFilter[]) =>
    setForm((prev) => ({ ...prev, taxonomy: f.length ? f : undefined }))

  // Merge the scalar form fields with the OR-chained chip lists. When chips are
  // present we send the plural fields (assembly_accs/seq_ids) and drop the
  // singular ones so the backend OR-chains them.
  const buildRequest = (base: AdvancedSearchRequest): AdvancedSearchRequest => {
    const req: AdvancedSearchRequest = { ...base }
    delete req.assembly_acc
    delete req.seq_id
    delete req.assembly_accs
    delete req.seq_ids
    delete req.assembly_accs_not
    delete req.seq_ids_not
    delete req.arm_contains_not
    if (assemblyAccs.length > 0) req.assembly_accs = assemblyAccs
    if (seqIds.length > 0) req.seq_ids = seqIds
    if (assemblyAccsNot.length > 0) req.assembly_accs_not = assemblyAccsNot
    if (seqIdsNot.length > 0) req.seq_ids_not = seqIdsNot
    if (armContainsNot && base.arm_contains) req.arm_contains_not = true
    return req
  }

  const runSearch = (req: AdvancedSearchRequest, size = pageSize) => {
    setLastReq(req)
    mutation.mutate({ ...req, limit: size })
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    runSearch(buildRequest(form))
  }

  const applyExample = (ex: AdvancedSearchRequest) => {
    setForm(ex)
    setAssemblyAccs([])
    setSeqIds([])
    setAssemblyAccsNot([])
    setSeqIdsNot([])
    setArmContainsNot(false)
    runSearch(buildRequest(ex))
  }

  // At least one filter must be set: any scalar form field, or any chip.
  const hasScalarFilter = Object.entries(form).some(([k, v]) =>
    k !== 'cursor' && k !== 'limit' && k !== 'assembly_acc' && k !== 'seq_id' &&
    v !== undefined && v !== '' && v !== null
  )
  const hasFilter =
    hasScalarFilter ||
    assemblyAccs.length > 0 ||
    seqIds.length > 0 ||
    assemblyAccsNot.length > 0 ||
    seqIdsNot.length > 0

  const handlePageSize = (n: number) => {
    setPageSize(n)
    if (lastReq) runSearch(lastReq, n)
  }

  const handleExport = async (fmt: ExportFormat, gz: boolean) => {
    setExportError(null)
    setExporting(true)
    try {
      // Export the exact same filters as the active search.
      const data = await exportAdvanced(lastReq ?? buildRequest(form), fmt, gz)
      downloadBlob(data, exportFilename(fmt, gz))
    } catch (e) {
      setExportError(e instanceof Error ? e.message : 'Export failed')
    } finally {
      setExporting(false)
    }
  }

  const handleClear = () => {
    setForm(emptyForm())
    setAssemblyAccs([])
    setSeqIds([])
    setAssemblyAccsNot([])
    setSeqIdsNot([])
    setArmContainsNot(false)
    setResult(null)
    setLastReq(null)
    setExportError(null)
  }

  // Active filters as removable chips. Scalar fields come from the form; the
  // OR-chained chip lists are surfaced as their own entries.
  const chips: [string, unknown][] = [
    ...Object.entries(form).filter(
      ([k, v]) =>
        v !== undefined && v !== '' && k !== 'limit' && k !== 'cursor' &&
        k !== 'assembly_acc' && k !== 'seq_id' && !HIDDEN_CHIP_KEYS.has(k),
    ),
    ...(assemblyAccs.length > 0 ? ([['assembly_accs', assemblyAccs]] as [string, unknown][]) : []),
    ...(seqIds.length > 0 ? ([['seq_ids', seqIds]] as [string, unknown][]) : []),
    ...(assemblyAccsNot.length > 0 ? ([['assembly_accs_not', assemblyAccsNot]] as [string, unknown][]) : []),
    ...(seqIdsNot.length > 0 ? ([['seq_ids_not', seqIdsNot]] as [string, unknown][]) : []),
    ...(armContainsNot && form.arm_contains ? ([['arm_contains_not', form.arm_contains]] as [string, unknown][]) : []),
    ...(form.spacer_contains_not && form.spacer_contains ? ([['spacer_contains_not', form.spacer_contains]] as [string, unknown][]) : []),
    ...(form.sequence_contains_not && form.sequence_contains ? ([['sequence_contains_not', form.sequence_contains]] as [string, unknown][]) : []),
  ]

  const removeChip = (k: string) => {
    if (k === 'assembly_accs') setAssemblyAccs([])
    else if (k === 'seq_ids') setSeqIds([])
    else if (k === 'assembly_accs_not') setAssemblyAccsNot([])
    else if (k === 'seq_ids_not') setSeqIdsNot([])
    else if (k === 'arm_contains_not') setArmContainsNot(false)
    else if (k === 'spacer_contains_not') set('spacer_contains_not', undefined)
    else if (k === 'sequence_contains_not') set('sequence_contains_not', undefined)
    else set(k as keyof AdvancedSearchRequest, undefined)
  }

  return (
    <div className="space-y-5">
      <div className="bg-blue-50 border border-blue-100 rounded-xl px-4 py-3 text-xs text-blue-700">
        Search across 1.08B mirror-repeat sites using multiple filters. Leave fields blank to match all. The table preview is paginated — use <strong>Export all results</strong> for the complete filtered dataset.
      </div>

      {/* Example queries */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Try an example</span>
        {EXAMPLES.map((ex) => (
          <button
            key={ex.label}
            type="button"
            onClick={() => applyExample(ex.form)}
            title={ex.hint}
            className="group inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 shadow-sm transition-all hover:border-indigo-400 hover:bg-indigo-50 disabled:opacity-50"
            disabled={mutation.isPending}
          >
            {ex.label}
            <span className="text-[10px] text-gray-400 group-hover:text-indigo-400">{ex.hint}</span>
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-6">
        <Section title="Location">
          <Field label="Assembly Accessions" tip="Matches ANY of these (OR). Type ≥2 characters of an accession or organism name to autocomplete.">
            <AutocompleteChipInput
              values={assemblyAccs}
              onChange={setAssemblyAccs}
              placeholder="e.g. GCF_000007185.1 ↵"
              suggestions={asmSuggestions(asmIncAuto.data)}
              onDraftChange={setAsmIncDraft}
            />
          </Field>
          <Field label="Sequence IDs (chromosomes)" tip="Matches ANY of these (OR). Autocomplete is scoped to the assembly accessions above — add some first.">
            <AutocompleteChipInput
              values={seqIds}
              onChange={setSeqIds}
              placeholder="e.g. NC_003551.1 ↵"
              suggestions={chrSuggestions(chrIncAuto.data)}
              onDraftChange={setChrIncDraft}
            />
          </Field>
          <Field label="Genomic Start ≥">
            <input type="number" min={0} className={inputCls} placeholder="bp"
              value={form.start ?? ''} onChange={(e) => set('start', e.target.value ? Number(e.target.value) : undefined)} />
          </Field>
          <Field label="Genomic End ≤">
            <input type="number" min={0} className={inputCls} placeholder="bp"
              value={form.end ?? ''} onChange={(e) => set('end', e.target.value ? Number(e.target.value) : undefined)} />
          </Field>
        </Section>

        {/* Exclude (NOT) filters — collapsible */}
        <details className="group rounded-lg border border-gray-200 bg-gray-50/30">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-gray-500 select-none">
            <ChevronDown size={14} className="transition-transform group-open:rotate-180" />
            Exclude (NOT)
            {(assemblyAccsNot.length + seqIdsNot.length) > 0 && (
              <span className="rounded-full bg-gray-200 px-1.5 py-0.5 text-[10px] font-medium text-gray-600">
                {assemblyAccsNot.length + seqIdsNot.length} active
              </span>
            )}
          </summary>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 px-3 pb-3 pt-1">
            <Field label="Exclude Assemblies (NOT)" tip="Excludes ANY of these (NOT IN). Type ≥2 characters of an accession or organism name to autocomplete.">
              <AutocompleteChipInput
                values={assemblyAccsNot}
                onChange={setAssemblyAccsNot}
                placeholder="e.g. GCF_000007185.1 ↵"
                accent="indigo"
                suggestions={asmSuggestions(asmExcAuto.data)}
                onDraftChange={setAsmExcDraft}
              />
            </Field>
            <Field label="Exclude Chromosomes (NOT)" tip="Excludes ANY of these. Autocomplete is scoped to the INCLUDED assembly accessions above — add some first.">
              <AutocompleteChipInput
                values={seqIdsNot}
                onChange={setSeqIdsNot}
                placeholder="e.g. NC_003551.1 ↵"
                accent="indigo"
                suggestions={chrSuggestions(chrExcAuto.data)}
                onDraftChange={setChrExcDraft}
              />
            </Field>
          </div>
        </details>

        <Section title="Repeat structure">
          <Field label="Perfect Repeat">
            <select className={`${inputCls} bg-white`} value={form.is_perfect === undefined ? '' : String(form.is_perfect)}
              onChange={(e) => set('is_perfect', e.target.value !== '' ? e.target.value === 'true' : undefined)}>
              <option value="">Any</option>
              <option value="true">Perfect only</option>
              <option value="false">Imperfect only</option>
            </select>
          </Field>
          <Field label="Arm Length (bp)" hint="min – max">
            <div className="flex items-center gap-1.5">
              <input type="number" min={0} className={`${inputCls} w-full`} placeholder="Min"
                value={form.min_arm_length ?? ''} onChange={(e) => set('min_arm_length', e.target.value ? Number(e.target.value) : undefined)} />
              <span className="text-gray-300 text-xs">–</span>
              <input type="number" min={0} className={`${inputCls} w-full`} placeholder="Max"
                value={form.max_arm_length ?? ''} onChange={(e) => set('max_arm_length', e.target.value ? Number(e.target.value) : undefined)} />
            </div>
          </Field>
          <Field label="Spacer Length (bp)" hint="min – max">
            <div className="flex items-center gap-1.5">
              <input type="number" min={0} className={`${inputCls} w-full`} placeholder="Min"
                value={form.min_spacer_length ?? ''} onChange={(e) => set('min_spacer_length', e.target.value ? Number(e.target.value) : undefined)} />
              <span className="text-gray-300 text-xs">–</span>
              <input type="number" min={0} className={`${inputCls} w-full`} placeholder="Max"
                value={form.max_spacer_length ?? ''} onChange={(e) => set('max_spacer_length', e.target.value ? Number(e.target.value) : undefined)} />
            </div>
          </Field>
          <Field label="Mirror Identity (%)" hint="min – max">
            <div className="flex items-center gap-1.5">
              <input type="number" step="0.1" min="0" max="100" className={`${inputCls} w-full`} placeholder="Min"
                value={form.min_mirror_identity ?? ''} onChange={(e) => set('min_mirror_identity', e.target.value ? Number(e.target.value) : undefined)} />
              <span className="text-gray-300 text-xs">–</span>
              <input type="number" step="0.1" min="0" max="100" className={`${inputCls} w-full`} placeholder="Max"
                value={form.max_mirror_identity ?? ''} onChange={(e) => set('max_mirror_identity', e.target.value ? Number(e.target.value) : undefined)} />
            </div>
          </Field>
          <Field label="Total Length (bp)" hint="full site, min – max">
            <div className="flex items-center gap-1.5">
              <input type="number" min={0} className={`${inputCls} w-full`} placeholder="Min"
                value={form.min_total_length ?? ''} onChange={(e) => set('min_total_length', e.target.value ? Number(e.target.value) : undefined)} />
              <span className="text-gray-300 text-xs">–</span>
              <input type="number" min={0} className={`${inputCls} w-full`} placeholder="Max"
                value={form.max_total_length ?? ''} onChange={(e) => set('max_total_length', e.target.value ? Number(e.target.value) : undefined)} />
            </div>
          </Field>
        </Section>

        <Section title="Base composition (0–100%)">
          <Field label="GA% (purine)" hint="min – max">
            <div className="flex items-center gap-1.5">
              <input type="number" step="1" min="0" max="100" className={`${inputCls} w-full`} placeholder="Min"
                value={form.min_ga_pct ?? ''} onChange={(e) => set('min_ga_pct', e.target.value ? Number(e.target.value) : undefined)} />
              <span className="text-gray-300 text-xs">–</span>
              <input type="number" step="1" min="0" max="100" className={`${inputCls} w-full`} placeholder="Max"
                value={form.max_ga_pct ?? ''} onChange={(e) => set('max_ga_pct', e.target.value ? Number(e.target.value) : undefined)} />
            </div>
          </Field>
          <Field label="CT% (pyrimidine)" hint="min – max">
            <div className="flex items-center gap-1.5">
              <input type="number" step="1" min="0" max="100" className={`${inputCls} w-full`} placeholder="Min"
                value={form.min_ct_pct ?? ''} onChange={(e) => set('min_ct_pct', e.target.value ? Number(e.target.value) : undefined)} />
              <span className="text-gray-300 text-xs">–</span>
              <input type="number" step="1" min="0" max="100" className={`${inputCls} w-full`} placeholder="Max"
                value={form.max_ct_pct ?? ''} onChange={(e) => set('max_ct_pct', e.target.value ? Number(e.target.value) : undefined)} />
            </div>
          </Field>
          <Field label="Arm Sequence Contains" hint={armContainsNot ? 'NOT active — excludes arms containing this' : 'matches either arm'}>
            <div className="flex items-center gap-1.5">
              <input className={`${inputCls} font-mono text-xs w-full`} placeholder="e.g. GAAGAA"
                value={form.arm_contains ?? ''} onChange={(e) => set('arm_contains', e.target.value.toUpperCase())} />
              <button
                type="button"
                onClick={() => setArmContainsNot((v) => !v)}
                title="Toggle NOT — exclude sites whose arm contains this motif"
                className={`shrink-0 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                  armContainsNot
                    ? 'bg-rose-600 text-white border-rose-600'
                    : 'bg-white text-gray-500 border-gray-200 hover:border-rose-300 hover:text-rose-500'
                }`}
              >
                NOT
              </button>
            </div>
          </Field>
          <Field label="Spacer Contains" hint={form.spacer_contains_not ? 'NOT active — excludes this spacer motif' : 'spacer sequence'}>
            <div className="flex items-center gap-1.5">
              <input className={`${inputCls} font-mono text-xs w-full`} placeholder="e.g. TTC"
                value={form.spacer_contains ?? ''} onChange={(e) => set('spacer_contains', e.target.value.toUpperCase())} />
              <button type="button" onClick={() => set('spacer_contains_not', !form.spacer_contains_not || undefined)}
                title="Toggle NOT — exclude sites whose spacer contains this"
                className={`shrink-0 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                  form.spacer_contains_not
                    ? 'bg-rose-600 text-white border-rose-600'
                    : 'bg-white text-gray-500 border-gray-200 hover:border-rose-300 hover:text-rose-500'
                }`}>NOT</button>
            </div>
          </Field>
          <Field label="Full Sequence Contains" hint={form.sequence_contains_not ? 'NOT active — excludes this subsequence' : 'whole site sequence'}>
            <div className="flex items-center gap-1.5">
              <input className={`${inputCls} font-mono text-xs w-full`} placeholder="e.g. GAGAGA"
                value={form.sequence_contains ?? ''} onChange={(e) => set('sequence_contains', e.target.value.toUpperCase())} />
              <button type="button" onClick={() => set('sequence_contains_not', !form.sequence_contains_not || undefined)}
                title="Toggle NOT — exclude sites whose full sequence contains this"
                className={`shrink-0 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                  form.sequence_contains_not
                    ? 'bg-rose-600 text-white border-rose-600'
                    : 'bg-white text-gray-500 border-gray-200 hover:border-rose-300 hover:text-rose-500'
                }`}>NOT</button>
            </div>
          </Field>
          <Field label="Motif presets" hint="biological motifs & enzyme sites → Full Sequence">
            <MotifPresets
              label="Pick motif"
              onPick={(seq, _name, negate) => {
                set('sequence_contains', seq)
                set('sequence_contains_not', negate || undefined)
              }}
            />
          </Field>
        </Section>

        <TaxonomyFilters value={taxonomy} onChange={setTaxonomy} />

        {/* Active filter chips */}
        {chips.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-t border-gray-100 pt-4">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-gray-400">Active</span>
            {chips.map(([k, v]) => (
              <span key={k} className="inline-flex items-center gap-1 rounded-full bg-indigo-50 border border-indigo-100 px-2.5 py-1 text-xs text-indigo-700">
                <span className="font-medium">{FILTER_LABELS[k] ?? k}</span>
                <span className="font-mono">{chipValue(k, v)}</span>
                <button type="button" onClick={() => removeChip(k)} className="text-indigo-400 hover:text-indigo-700">
                  <X size={11} />
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="flex gap-2 pt-1">
          <button type="submit"
            className="bg-indigo-600 text-white px-6 py-2 rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed font-semibold transition"
            disabled={mutation.isPending || !hasFilter}
            title={!hasFilter ? 'Add at least one filter before searching' : undefined}>
            {mutation.isPending ? 'Searching…' : 'Search'}
          </button>
          <button type="button"
            className="border border-gray-200 px-4 py-2 rounded-lg text-gray-600 hover:bg-gray-50 transition"
            onClick={handleClear}>
            Clear
          </button>
        </div>
      </form>

      {mutation.isError && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 text-sm flex items-start gap-2">
          <span className="font-semibold">Error:</span>
          <span>{(mutation.error as Error).message}</span>
        </div>
      )}

      {mutation.isPending && (
        <div className="flex items-center gap-3 text-sm text-gray-500 py-4">
          <div className="w-5 h-5 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin flex-shrink-0" />
          Searching 1.08B sites…
        </div>
      )}

      {/* Initial empty state — before any search has run */}
      {!result && !mutation.isPending && !mutation.isError && (
        <div className="bg-white rounded-xl border border-dashed border-gray-200 p-10 flex flex-col items-center text-center gap-2">
          <div className="bg-indigo-50 text-indigo-500 rounded-full p-3">
            <SearchIcon size={22} />
          </div>
          <p className="text-sm font-medium text-gray-600">Set filters or pick an example to begin</p>
          <p className="text-xs text-gray-400 max-w-sm">
            Combine assembly, sequence, length, identity, and base-composition filters to narrow down the 1.08B mirror-repeat sites.
          </p>
        </div>
      )}

      {/* No matches */}
      {result && !mutation.isPending && result.items.length === 0 && (
        <div className="bg-white rounded-xl border border-dashed border-gray-200 p-10 flex flex-col items-center text-center gap-2">
          <div className="bg-amber-50 text-amber-500 rounded-full p-3">
            <SearchX size={22} />
          </div>
          <p className="text-sm font-medium text-gray-600">No sites matched these filters</p>
          <p className="text-xs text-gray-400">Try loosening a range or clearing a field.</p>
        </div>
      )}

      {result && !mutation.isPending && result.items.length > 0 && (
        <div className="space-y-3">
          <ResultsToolbar
            count={result.returned}
            truncated={result.next_cursor != null}
            pageSize={pageSize}
            onPageSizeChange={handlePageSize}
            onExport={handleExport}
            exporting={exporting}
            exportError={exportError}
          />
          {scoring.Panel}
          <div className="overflow-auto max-h-[500px] rounded-xl shadow-sm border border-gray-100">
            <table className="min-w-full text-xs bg-white">
              <thead className="bg-slate-50 text-gray-600 sticky top-0 border-b">
                <tr>
                  {['ID', 'Assembly', 'Sequence ID', 'Start', 'End', 'Arm bp', 'Spacer bp', 'GA%', 'CT%', 'Identity', 'Left arm', 'Right arm', 'Spacer seq', 'Full seq', 'Total bp', 'Perfect'].map((h) => (
                    <th key={h} className="px-3 py-2 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                  {scoring.headCells}
                </tr>
              </thead>
              <tbody>
                {result.items.map((s, i) => (
                  <tr key={s.id} className={`border-t hover:bg-indigo-50/40 ${i % 2 ? 'bg-gray-50/50' : ''}`}>
                    <td className="px-3 py-1.5 text-gray-400 font-mono">{s.id}</td>
                    <td className="px-3 py-1.5 font-mono text-gray-700">{s.assembly_acc}</td>
                    <td className="px-3 py-1.5 font-mono text-gray-700">{s.seq_id}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.start.toLocaleString()}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.end.toLocaleString()}</td>
                    <td className="px-3 py-1.5 tabular-nums font-medium">{s.arm_length}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.spacer_length}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.ga_pct.toFixed(0)}%</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.ct_pct.toFixed(0)}%</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.mirror_identity.toFixed(1)}%</td>
                    <td className="px-3 py-1.5 font-mono text-indigo-700 max-w-[160px] truncate" title={s.left_arm ?? ''}>{s.left_arm}</td>
                    <td className="px-3 py-1.5 font-mono text-indigo-700 max-w-[160px] truncate" title={s.right_arm ?? ''}>{s.right_arm}</td>
                    <td className="px-3 py-1.5 font-mono text-emerald-700 max-w-[140px] truncate" title={s.spacer_sequence ?? ''}>{s.spacer_sequence ?? '—'}</td>
                    <td className="px-3 py-1.5 font-mono text-gray-600 max-w-[240px] truncate" title={s.full_sequence ?? ''}>{s.full_sequence ?? '—'}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.total_length ?? '—'}</td>
                    <td className="px-3 py-1.5">
                      <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${s.is_perfect ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-100 text-gray-500'}`}>
                        {s.is_perfect ? 'Perfect' : 'No'}
                      </span>
                    </td>
                    {scoring.rowCells(s.id)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {scoring.Viz}

          {/* Export panel — exports the full result set using the CURRENT filters */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4">
            <div className="flex items-center gap-2">
              <Download size={15} className="text-indigo-600" />
              <h3 className="text-sm font-semibold text-gray-800">Export ALL matching sites (full dataset — may take a while)</h3>
            </div>
            <p className="text-xs text-amber-600 bg-amber-50 border border-amber-100 rounded-lg px-3 py-2">
              <strong>Note:</strong> this exports <strong>every row</strong> matching the current filters — the entire
              filtered dataset, not just the preview page shown above. Large or unfiltered exports may take several minutes.
            </p>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5 items-start">
              {/* Format selector */}
              <div className="space-y-2">
                <p className="text-[11px] font-semibold text-gray-500 uppercase tracking-wide">Format</p>
                <div className="space-y-2">
                  {EXPORT_FORMATS.map((f) => (
                    <button
                      key={f.value}
                      type="button"
                      onClick={() => setExportFmt(f.value)}
                      className={`w-full text-left px-4 py-2.5 rounded-xl border transition ${
                        exportFmt === f.value
                          ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                          : 'bg-white text-gray-700 border-gray-200 hover:border-indigo-300'
                      }`}
                    >
                      <div className="font-semibold text-sm">{f.label}</div>
                      <div className={`text-xs mt-0.5 ${exportFmt === f.value ? 'text-indigo-200' : 'text-gray-400'}`}>{f.desc}</div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Options + download */}
              <div className="space-y-4 text-sm">
                <label className="flex items-center gap-2 text-xs text-gray-500 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={exportGz}
                    onChange={(e) => setExportGz(e.target.checked)}
                    className="rounded text-indigo-600"
                  />
                  Compress with gzip (.gz) — saves 10–20× bandwidth
                </label>

                {exportError && (
                  <div className="text-red-600 text-xs bg-red-50 border border-red-100 p-3 rounded-lg">{exportError}</div>
                )}

                <button
                  type="button"
                  onClick={() => handleExport(exportFmt, exportGz)}
                  disabled={exporting}
                  className="w-full bg-indigo-600 text-white py-2.5 rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed font-semibold transition flex items-center justify-center gap-2"
                >
                  {exporting ? (
                    <>
                      <span className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                      Exporting…
                    </>
                  ) : (
                    <>
                      <Download size={15} />
                      Export ALL as {EXPORT_FORMATS.find((f) => f.value === exportFmt)?.label}{exportGz ? ' (.gz)' : ''}
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
