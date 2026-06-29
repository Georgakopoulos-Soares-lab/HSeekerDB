// src/components/AssemblyProfile.tsx — F5: Per-Assembly Profile
import { useState, useCallback, useEffect, useMemo } from 'react'
import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ExternalLink } from 'lucide-react'
import { fetchAssemblies, fetchAssembly, fetchChromosomeSummary, fetchRegions, fetchDensityWindows } from '../api/queries'
import type { AssemblyListItem, AssemblyMetadata } from '../api/types'
import Combobox from './Combobox'
import FilterBar from './FilterBar'
import type { FilterConfig, FilterState } from './FilterBar'
import { PAGE_SIZES } from './ResultsToolbar'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  AreaChart, Area, ReferenceLine,
} from 'recharts'

function colorForDensity(density: number, maxDensity: number): string {
  if (maxDensity === 0) return '#f3f4f6'
  const t = Math.min(density / maxDensity, 1)
  const r = Math.round(99 + (239 - 99) * t)
  const g = Math.round(102 - (102 - 68) * t)
  const b = Math.round(241 - (241 - 68) * t)
  return `rgb(${r},${g},${b})`
}

// Density windows are unavailable for the current dataset (the endpoint returns []),
// but the heatmap/Manhattan UI is kept and typed for when the data returns.
interface DensityWindow {
  window_start: number
  window_end: number
  total_sites: number
  perfect_sites: number
  density: number
}

const WINDOW_SIZES = [
  { label: '1 kb', value: 1000 },
  { label: '100 kb', value: 100000 },
  { label: '1 Mb', value: 1000000 },
]

// Prepopulated example organism searches — one click runs the search.
const SEARCH_EXAMPLES = ['Homo sapiens', 'Mus musculus', 'Arabidopsis', 'Saccharomyces']

type MetadataItem = {
  label: string
  rawValue: unknown
  value: ReactNode
}

function hasMetadataValue(value: unknown) {
  return value !== null && value !== undefined && (typeof value !== 'string' || value.trim() !== '')
}

function formatBp(value: number | null) {
  return value != null ? `${value.toLocaleString()} bp` : null
}

function formatInt(value: number | null) {
  return value != null ? value.toLocaleString() : null
}

function formatPercent(value: number | null) {
  return value != null ? `${value.toFixed(2)}%` : null
}

function formatDate(value: string | null) {
  if (!value) return null
  return value.slice(0, 10)
}

function ncbiAssemblyUrl(accession: string) {
  return `https://www.ncbi.nlm.nih.gov/datasets/genome/${encodeURIComponent(accession)}/`
}

function genbankAssemblyUrl(accession: string) {
  return `https://www.ncbi.nlm.nih.gov/assembly/${encodeURIComponent(accession)}/`
}

function taxUrl(taxId: number) {
  return `https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=${taxId}`
}

function externalLinkClass(compact = false) {
  return [
    'inline-flex items-center gap-1 rounded-md border border-indigo-100 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 transition-colors',
    compact ? 'px-1.5 py-0.5 text-[10px]' : 'px-2 py-1 text-xs font-medium',
  ].join(' ')
}

function AssemblyReferenceLinks({ accession, compact = false }: { accession: string; compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <a
        href={ncbiAssemblyUrl(accession)}
        target="_blank"
        rel="noreferrer"
        onClick={(e) => e.stopPropagation()}
        className={externalLinkClass(compact)}
      >
        NCBI <ExternalLink size={compact ? 10 : 12} />
      </a>
      <a
        href={genbankAssemblyUrl(accession)}
        target="_blank"
        rel="noreferrer"
        onClick={(e) => e.stopPropagation()}
        className={externalLinkClass(compact)}
      >
        GenBank <ExternalLink size={compact ? 10 : 12} />
      </a>
    </span>
  )
}

function AssemblyAccessionValue({ accession }: { accession: string }) {
  return (
    <span className="flex flex-wrap items-center gap-2">
      <span className="font-mono">{accession}</span>
      <AssemblyReferenceLinks accession={accession} />
    </span>
  )
}

function AssemblyLevelVisualization({ metadata }: { metadata: AssemblyMetadata }) {
  const perfectSites = metadata.perfect_sites ?? 0
  const totalSites = metadata.total_sites ?? 0
  const contextMetrics = [
    { label: 'Total candidate sites', value: formatInt(totalSites) },
    { label: 'Perfect sites', value: formatInt(perfectSites) },
    { label: 'Chromosomes', value: formatInt(metadata.unique_chromosomes) },
  ].filter((item) => hasMetadataValue(item.value))

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4">
      <div>
        <h3 className="font-semibold text-gray-700 text-sm">Assembly-Level Site Summary</h3>
        <p className="text-xs text-gray-400 mt-0.5">
          Mirror-repeat site counts for this assembly.
        </p>
      </div>

      {contextMetrics.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          {contextMetrics.map((item) => (
            <div key={item.label} className="rounded-lg border border-gray-100 bg-slate-50 px-3 py-2">
              <div className="text-[10px] uppercase text-gray-400 font-semibold tracking-wide">{item.label}</div>
              <div className="text-sm font-semibold text-gray-800 tabular-nums mt-0.5">{item.value}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function AssemblyProfile() {
  const [selected, setSelected] = useState<string>('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [debounceTimer, setDebounceTimer] = useState<ReturnType<typeof setTimeout> | null>(null)
  const [viewMode, setViewMode] = useState<'table' | 'chart'>('table')
  const [sortBy, setSortBy] = useState<'total_sites' | 'perfect_sites'>('total_sites')
  const [cursor, setCursor] = useState<number | undefined>()
  const [history, setHistory] = useState<number[]>([])
  const [sitesPageSize, setSitesPageSize] = useState(50)
  const [detailTab, setDetailTab] = useState<'metadata' | 'sequences' | 'density'>('metadata')
  const [densityChromosome, setDensityChromosome] = useState('')
  const [windowSize, setWindowSize] = useState(100000)
  const [densityView, setDensityView] = useState<'heatmap' | 'manhattan'>('heatmap')

  const [filters, setFilters] = useState<FilterState>({})

  const handleSearchChange = useCallback((val: string) => {
    if (debounceTimer) clearTimeout(debounceTimer)
    const t = setTimeout(() => setDebouncedSearch(val), 350)
    setDebounceTimer(t)
  }, [debounceTimer])

  const applyExampleSearch = useCallback((term: string) => {
    if (debounceTimer) clearTimeout(debounceTimer)
    setDebouncedSearch(term)
  }, [debounceTimer])

  const { data: assemblies, isLoading, isFetching: isFetchingAssemblies } = useQuery({
    queryKey: ['assemblies', debouncedSearch],
    queryFn: () => fetchAssemblies(debouncedSearch, 200),
  })

  // Distinct assembly levels that actually exist in the DB — drives the chart legend.
  const { data: metadata } = useQuery({
    queryKey: ['assembly', selected],
    queryFn: () => fetchAssembly(selected),
    enabled: !!selected,
  })

  const { data: chrSummary } = useQuery({
    queryKey: ['chrSummary', selected],
    queryFn: () => fetchChromosomeSummary(selected),
    enabled: !!selected,
  })

  const resetSiteCursor = useCallback(() => {
    setCursor(undefined)
    setHistory([])
  }, [])

  const handleFilterChange = useCallback((key: string, value: string) => {
    setFilters((prev) => ({ ...prev, [key]: value }))
    resetSiteCursor()
  }, [resetSiteCursor])

  const handleClearAll = useCallback(() => {
    setFilters({})
    resetSiteCursor()
  }, [resetSiteCursor])

  // ── Declarative filter schema for the Sequences sub-tab ─────────────────
  // Defined after chrSummary to avoid Temporal Dead Zone reference error
  const filterSchema: FilterConfig[] = useMemo(() => [
    {
      id: 'seq_id',
      label: 'Chromosome',
      type: 'combobox',
      placeholder: 'All chromosomes',
      getOptions: () => (chrSummary ?? []).map((c) => ({
        value: c.seq_id,
        label: c.chromosome_name ?? c.seq_id,
        sublabel: `${c.total_sites.toLocaleString()} sites`,
      })),
    },
    {
      id: 'is_perfect',
      label: 'Symmetry',
      type: 'select',
      options: [
        { value: '', label: 'All sites' },
        { value: '1', label: 'Perfect only' },
        { value: '0', label: 'Imperfect only' },
      ],
    },
    {
      id: 'start',
      label: 'Start ≥',
      type: 'number',
      placeholder: 'Min start',
      min: 0,
    },
    {
      id: 'end',
      label: 'End ≤',
      type: 'number',
      placeholder: 'Max end',
      min: 0,
    },
    {
      id: 'arm_length',
      label: 'Arm (bp)',
      type: 'range',
      minKey: 'min_arm',
      maxKey: 'max_arm',
      min: 0,
      max: 505,
    },
    {
      id: 'spacer_length',
      label: 'Spacer (bp)',
      type: 'range',
      minKey: 'min_spacer',
      maxKey: 'max_spacer',
      min: 0,
    },
    {
      id: 'ga_pct',
      label: 'GA %',
      type: 'range',
      minKey: 'min_ga',
      maxKey: 'max_ga',
      min: 0,
      max: 100,
      step: 1,
    },
    {
      id: 'ct_pct',
      label: 'CT %',
      type: 'range',
      minKey: 'min_ct',
      maxKey: 'max_ct',
      min: 0,
      max: 100,
      step: 1,
    },
  ], [chrSummary])

  const regionParams = useMemo(() => {
    const params: Record<string, unknown> = { assembly: selected, limit: sitesPageSize, cursor }
    // Map filter state values to API params — convert numbers, skip empties
    for (const [key, val] of Object.entries(filters)) {
      if (val === '' || val === undefined) continue
      if (['min_arm', 'max_arm', 'min_spacer', 'max_spacer', 'start', 'end'].includes(key)) {
        const n = Number(val)
        if (!isNaN(n)) params[key] = n
      } else if (['min_ga', 'max_ga', 'min_ct', 'max_ct'].includes(key)) {
        const n = Number(val)
        if (!isNaN(n)) params[key] = n
      } else if (key === 'is_perfect') {
        params[key] = val === '1'
      } else {
        params[key] = val
      }
    }
    return params as Parameters<typeof fetchRegions>[0]
  }, [selected, filters, cursor, sitesPageSize])

  const { data: regions, isLoading: isLoadingRegions, isFetching: isFetchingRegions } = useQuery({
    queryKey: ['assembly-regions', regionParams],
    queryFn: () => fetchRegions(regionParams),
    enabled: !!selected,
  })

  const { data: windows, isLoading: isLoadingWindows } = useQuery({
    queryKey: ['densityWindows', selected, densityChromosome, windowSize],
    queryFn: () =>
      fetchDensityWindows({ assembly: selected, seq_id: densityChromosome || undefined, window_size: windowSize }) as Promise<DensityWindow[]>,
    enabled: !!selected && !!densityChromosome,
  })

  // Auto-select first chromosome when entering density tab
  useEffect(() => {
    if (detailTab === 'density' && chrSummary && chrSummary.length > 0 && !densityChromosome) {
      setDensityChromosome(chrSummary[0].seq_id)
    }
  }, [detailTab, chrSummary, densityChromosome])

  const maxDensity = windows && windows.length > 0 ? Math.max(...windows.map((w) => w.density)) : 1

  const handleNextSites = () => {
    if (regions?.next_cursor) {
      setHistory((h) => [...h, cursor ?? 0])
      setCursor(regions.next_cursor)
    }
  }

  const handlePrevSites = () => {
    const prev = [...history]
    const last = prev.pop()
    setHistory(prev)
    setCursor(last === 0 ? undefined : last)
  }

  const chartData = useMemo(() => {
    if (!assemblies) return []
    return [...assemblies]
      .sort((a, b) => b[sortBy] - a[sortBy])
      .slice(0, 50)
  }, [assemblies, sortBy])

  const metadataItems = useMemo(() => {
    if (!metadata) return []
    const maybeLink = (label: string, value: string | null, href: string | null): MetadataItem => ({
      label,
      rawValue: value,
      value: value && href
        ? (
            <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-700 hover:underline">
              {value} <ExternalLink size={12} />
            </a>
          )
        : value,
    })

    const items: MetadataItem[] = [
      { label: 'Accession', rawValue: metadata.accession, value: <AssemblyAccessionValue accession={metadata.accession} /> },
      { label: 'RefSeq Accession', rawValue: metadata.refseq_accession, value: metadata.refseq_accession ? <AssemblyAccessionValue accession={metadata.refseq_accession} /> : null },
      { label: 'Organism', rawValue: metadata.organism_name, value: metadata.organism_name },
      { label: 'Common Name', rawValue: metadata.common_name, value: metadata.common_name },
      { label: 'Infraspecific Name', rawValue: metadata.infraspecific_name, value: metadata.infraspecific_name },
      { label: 'Assembly Level', rawValue: metadata.assembly_level, value: metadata.assembly_level },
      { label: 'Assembly Status', rawValue: metadata.assembly_status, value: metadata.assembly_status },
      { label: 'Assembly Name', rawValue: metadata.assembly_name, value: metadata.assembly_name },
      { label: 'Release Date', rawValue: metadata.release_date, value: formatDate(metadata.release_date) },
      { label: 'Sequence Release Date', rawValue: metadata.seq_rel_date, value: formatDate(metadata.seq_rel_date) },
      {
        label: 'Tax ID',
        rawValue: metadata.tax_id,
        value: metadata.tax_id != null
          ? (
              <a href={taxUrl(metadata.tax_id)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-700 hover:underline">
                {metadata.tax_id} <ExternalLink size={12} />
              </a>
            )
          : null,
      },
      {
        label: 'Species Tax ID',
        rawValue: metadata.species_tax_id,
        value: metadata.species_tax_id != null
          ? (
              <a href={taxUrl(metadata.species_tax_id)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-700 hover:underline">
                {metadata.species_tax_id} <ExternalLink size={12} />
              </a>
            )
          : null,
      },
      { label: 'Total Length', rawValue: metadata.total_length, value: formatBp(metadata.total_length) },
      { label: 'Ungapped Length', rawValue: metadata.ungapped_length, value: formatBp(metadata.ungapped_length) },
      { label: 'Chromosomes', rawValue: metadata.num_chromosomes, value: formatInt(metadata.num_chromosomes) },
      { label: 'Scaffolds', rawValue: metadata.num_scaffolds, value: formatInt(metadata.num_scaffolds) },
      { label: 'Contigs', rawValue: metadata.num_contigs, value: formatInt(metadata.num_contigs) },
      { label: 'Scaffold N50', rawValue: metadata.scaffold_n50, value: formatBp(metadata.scaffold_n50) },
      { label: 'Scaffold L50', rawValue: metadata.scaffold_l50, value: formatInt(metadata.scaffold_l50) },
      { label: 'Contig N50', rawValue: metadata.contig_n50, value: formatBp(metadata.contig_n50) },
      { label: 'Contig L50', rawValue: metadata.contig_l50, value: formatInt(metadata.contig_l50) },
      { label: 'GC %', rawValue: metadata.gc_percent, value: formatPercent(metadata.gc_percent) },
      { label: 'Annotation Source', rawValue: metadata.annotation_source, value: metadata.annotation_source },
      { label: 'Gene Count', rawValue: metadata.gene_count_total, value: formatInt(metadata.gene_count_total) },
      { label: 'Protein-coding Genes', rawValue: metadata.gene_count_protein, value: formatInt(metadata.gene_count_protein) },
      maybeLink('BioProject', metadata.bioproject, metadata.bioproject ? `https://www.ncbi.nlm.nih.gov/bioproject/${encodeURIComponent(metadata.bioproject)}` : null),
      maybeLink('BioSample', metadata.biosample, metadata.biosample ? `https://www.ncbi.nlm.nih.gov/biosample/${encodeURIComponent(metadata.biosample)}` : null),
      { label: 'Total Candidate Sites', rawValue: metadata.total_sites, value: formatInt(metadata.total_sites) },
      { label: 'Perfect Sites', rawValue: metadata.perfect_sites, value: formatInt(metadata.perfect_sites) },
      { label: 'Chromosomes (with sites)', rawValue: metadata.unique_chromosomes, value: formatInt(metadata.unique_chromosomes) },
      { label: 'Metadata Fetched', rawValue: metadata.fetched_at, value: formatDate(metadata.fetched_at) },
    ]
    return items.filter((item) => hasMetadataValue(item.rawValue) && hasMetadataValue(item.value))
  }, [metadata])

  return (
    <div className="space-y-5">
      {!selected && (
        <>
          <div className="flex flex-wrap gap-x-2 gap-y-1.5 items-center">
            <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide mr-1">Try</span>
            {SEARCH_EXAMPLES.map((term) => (
              <button
                key={term}
                type="button"
                onClick={() => applyExampleSearch(term)}
                className={`rounded-full border px-3 py-1 text-xs font-medium italic transition-all ${
                  debouncedSearch === term
                    ? 'border-indigo-500 bg-indigo-600 text-white not-italic shadow-sm'
                    : 'border-indigo-200 bg-white text-indigo-700 hover:border-indigo-400 hover:bg-indigo-50'
                }`}
              >
                {term}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap gap-3 items-center">
            <Combobox
              className="w-80"
              placeholder="Search accession or organism name…"
              value=""
              options={(assemblies ?? []).map((a) => ({
                value: a.accession,
                label: a.organism_name ?? a.accession,
                sublabel: `${a.accession} · ${a.total_sites.toLocaleString()} sites`,
              }))}
              onInputChange={handleSearchChange}
              onChange={(acc) => { if (acc) setSelected(acc) }}
              loading={isFetchingAssemblies}
            />
            {isLoading && <div className="w-4 h-4 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />}
            {assemblies && !isLoading && (
              <span className="text-xs text-gray-400">
                {assemblies.length.toLocaleString()} assembl{assemblies.length === 1 ? 'y' : 'ies'}{assemblies.length === 200 ? ' (top 200)' : ''}
              </span>
            )}

            {/* View toggle */}
            <div className="ml-auto flex items-center gap-1 bg-slate-100 rounded-lg p-1">
              {(['table', 'chart'] as const).map((mode) => (
                <button
                  key={mode}
                  onClick={() => setViewMode(mode)}
                  className={`px-3 py-1 rounded-md text-xs font-medium transition-all ${
                    viewMode === mode
                      ? 'bg-white shadow text-indigo-700'
                      : 'text-gray-500 hover:text-gray-700'
                  }`}
                >
                  {mode === 'table' ? 'Table' : 'Chart'}
                </button>
              ))}
            </div>
          </div>

          {viewMode === 'table' && (
            <div className="overflow-auto rounded-xl shadow-sm border border-gray-100 max-h-[60vh]">
              <table className="min-w-full text-sm bg-white">
                <thead className="bg-slate-50 text-gray-600 sticky top-0 border-b">
                  <tr>
                    {['Accession', 'Organism', 'Level', 'Total Sites', 'Perfect Sites', 'Perfect %'].map((h) => (
                      <th key={h} className="px-4 py-2 text-left font-semibold whitespace-nowrap">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {assemblies?.map((a, i) => (
                    <tr
                      key={a.accession}
                      className={`cursor-pointer hover:bg-indigo-50/40 ${i % 2 ? 'bg-gray-50/50' : ''}`}
                      onClick={() => setSelected(a.accession)}
                    >
                      <td className="px-4 py-2 text-xs">
                        <div className="flex flex-col gap-1">
                          <span className="font-mono text-indigo-700 font-semibold">{a.accession}</span>
                          <AssemblyReferenceLinks accession={a.accession} compact />
                        </div>
                      </td>
                      <td className="px-4 py-2">
                        {a.organism_name
                          ? <span className="text-gray-800 italic">{a.organism_name}</span>
                          : <span className="inline-flex items-center gap-1 text-xs text-amber-600 bg-amber-50 rounded-full px-2 py-0.5">Pending</span>
                        }
                      </td>
                      <td className="px-4 py-2 text-gray-500 text-xs">{a.assembly_level ?? '—'}</td>
                      <td className="px-4 py-2 tabular-nums">{a.total_sites.toLocaleString()}</td>
                      <td className="px-4 py-2 tabular-nums font-medium">{a.perfect_sites.toLocaleString()}</td>
                      <td className="px-4 py-2 tabular-nums">{a.total_sites > 0 ? ((a.perfect_sites / a.total_sites) * 100).toFixed(2) : '0.00'}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {viewMode === 'chart' && assemblies && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-3">
              <div className="flex flex-wrap gap-3 items-center justify-between">
                <div>
                  <h3 className="font-semibold text-gray-700 text-sm">Top 50 Assemblies — Comparative View</h3>
                  <p className="text-xs text-gray-400 mt-0.5">
                    Click a bar to open that assembly's detailed profile.
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-500">
                  <span>Sort by:</span>
                  {([['total_sites', 'Total Sites'], ['perfect_sites', 'Perfect Sites']] as const).map(([key, label]) => (
                    <button
                      key={key}
                      onClick={() => setSortBy(key)}
                      className={`px-2 py-1 rounded-md border text-xs font-medium transition-all ${
                        sortBy === key
                          ? 'bg-indigo-600 text-white border-indigo-600'
                          : 'bg-white text-gray-600 border-gray-200 hover:border-indigo-400'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <ResponsiveContainer width="100%" height={Math.max(300, chartData.length * 22)}>
                <BarChart
                  data={chartData}
                  layout="vertical"
                  margin={{ top: 4, right: 64, left: 8, bottom: 4 }}
                  onClick={(e) => {
                    const row = (e as { activePayload?: Array<{ payload?: AssemblyListItem }> } | undefined)
                      ?.activePayload?.[0]?.payload
                    if (row) {
                      setSelected(row.accession)
                    }
                  }}
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis
                    type="number"
                    tickFormatter={(v: number) =>
                      v >= 1e6
                        ? `${(v / 1e6).toFixed(1)}M`
                        : v >= 1000
                        ? `${(v / 1000).toFixed(0)}k`
                        : String(v)
                    }
                    tick={{ fontSize: 10 }}
                  />
                  <YAxis
                    type="category"
                    dataKey="organism_name"
                    tick={{ fontSize: 9 }}
                    width={140}
                    tickFormatter={(v: string | null, index: number) =>
                      v ? (v.length > 22 ? v.slice(0, 21) + '…' : v) : chartData[index]?.accession ?? ''
                    }
                  />
                  <Tooltip
                    formatter={(v: unknown, _name: unknown, props: { payload?: AssemblyListItem }) => {
                      const row = props.payload
                      if (!row) return [String(v), '']
                      return [(v as number).toLocaleString(), sortBy === 'total_sites' ? 'Total Sites' : 'Perfect Sites']
                    }}
                    labelFormatter={(_label: unknown, payload: readonly { payload?: AssemblyListItem }[]) => {
                      const row = payload?.[0]?.payload
                      return row ? `${row.organism_name ?? row.accession} (${row.accession})` : ''
                    }}
                  />
                  <Bar dataKey={sortBy} name="Value" radius={[0, 3, 3, 0]} cursor="pointer" fill="#4f46e5" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </>
      )}

      {/* Detailed assembly view */}
      {selected && metadata && (
        <div className="space-y-4">
          <button className="text-sm text-indigo-600 hover:underline font-medium" onClick={() => setSelected('')}>
            ← Back to list
          </button>

          {/* Sub-tab navigation */}
          <div className="flex gap-1 bg-slate-100 rounded-lg p-1 self-start">
            {([
              { id: 'metadata', label: 'Assembly Metadata' },
              { id: 'sequences', label: 'Sequences' },
              { id: 'density', label: 'Density Heatmap' },
            ] as const).map((tab) => (
              <button
                key={tab.id}
                onClick={() => setDetailTab(tab.id)}
                className={`px-4 py-1.5 rounded-md text-sm font-medium transition-all ${
                  detailTab === tab.id
                    ? 'bg-white shadow text-indigo-700'
                    : 'text-gray-500 hover:text-gray-700'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* Assembly Metadata tab */}
          {detailTab === 'metadata' && (
            <div className="space-y-4">
              <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 grid grid-cols-2 md:grid-cols-3 gap-4 text-sm">
                {metadataItems.map((item) => (
                  <div key={item.label} className="flex flex-col min-w-0">
                    <span className="text-xs text-gray-400 uppercase">{item.label}</span>
                    <span className="font-medium text-gray-800 break-words">{item.value}</span>
                  </div>
                ))}
              </div>

              <AssemblyLevelVisualization metadata={metadata} />
            </div>
          )}

          {/* Sequences tab */}
          {detailTab === 'sequences' && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="font-semibold text-gray-700 text-sm">H-DNA Candidate Sites</h3>
                  <p className="text-xs text-gray-400 mt-0.5">
                    Browse the underlying sites for this assembly with chromosome, symmetry, and arm-length filters.
                  </p>
                </div>
                {regions && (
                  <p className="text-xs text-gray-400">
                    Showing {regions.returned} rows {isFetchingRegions ? <span className="text-indigo-400">· refreshing…</span> : ''}
                  </p>
                )}
              </div>

              <FilterBar
                schema={filterSchema}
                filters={filters}
                onFilterChange={handleFilterChange}
                onClearAll={handleClearAll}
              />

              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <button
                    className="px-3 py-1.5 rounded-lg border text-sm disabled:opacity-40 hover:bg-gray-50 transition-colors"
                    onClick={handlePrevSites}
                    disabled={history.length === 0}
                  >
                    ← Prev
                  </button>
                  <button
                    className="px-3 py-1.5 rounded-lg border text-sm disabled:opacity-40 hover:bg-gray-50 transition-colors"
                    onClick={handleNextSites}
                    disabled={!regions?.next_cursor}
                  >
                    Next →
                  </button>
                </div>
                <label className="flex items-center gap-1.5 text-xs text-gray-500">
                  <span className="font-medium">Rows per page</span>
                  <select
                    className="border border-gray-200 rounded-lg px-2 py-1.5 text-xs bg-white focus:border-indigo-400 focus:outline-none"
                    value={sitesPageSize}
                    onChange={(e) => { setSitesPageSize(Number(e.target.value)); resetSiteCursor() }}
                  >
                    {PAGE_SIZES.map((n) => (
                      <option key={n} value={n}>{n}</option>
                    ))}
                  </select>
                </label>
              </div>

              {isLoadingRegions && (
                <div className="flex items-center justify-center py-10">
                  <div className="w-7 h-7 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
                </div>
              )}

              {regions && (
                <div className="overflow-auto rounded-xl border border-gray-100">
                  <table className="min-w-full text-xs bg-white">
                    <thead className="bg-slate-50 text-gray-600 border-b">
                      <tr>
                        {['ID', 'Sequence ID', 'Start', 'End', 'Arm bp', 'Spacer bp', 'Left Arm', 'Right Arm', 'Spacer seq', 'Full seq', 'Total bp', 'GA %', 'CT %', 'Identity', 'Symmetry'].map((h) => (
                          <th key={h} className="px-3 py-2 text-left font-semibold whitespace-nowrap">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {regions.items.map((s, i) => (
                        <tr key={s.id} className={`border-t hover:bg-indigo-50/40 ${i % 2 ? 'bg-gray-50/50' : ''}`}>
                          <td className="px-3 py-1.5 text-gray-400 font-mono">{s.id}</td>
                          <td className="px-3 py-1.5 font-mono text-gray-700">{s.seq_id}</td>
                          <td className="px-3 py-1.5 tabular-nums">{s.start.toLocaleString()}</td>
                          <td className="px-3 py-1.5 tabular-nums">{s.end.toLocaleString()}</td>
                          <td className="px-3 py-1.5 tabular-nums font-medium">{s.arm_length}</td>
                          <td className="px-3 py-1.5 tabular-nums">{s.spacer_length}</td>
                          <td className="px-3 py-1.5 font-mono text-indigo-700 max-w-[220px] truncate" title={s.left_arm ?? ''}>{s.left_arm ?? '—'}</td>
                          <td className="px-3 py-1.5 font-mono text-indigo-700 max-w-[220px] truncate" title={s.right_arm ?? ''}>{s.right_arm ?? '—'}</td>
                          <td className="px-3 py-1.5 font-mono text-emerald-700 max-w-[160px] truncate" title={s.spacer_sequence ?? ''}>{s.spacer_sequence ?? '—'}</td>
                          <td className="px-3 py-1.5 font-mono text-gray-600 max-w-[260px] truncate" title={s.full_sequence ?? ''}>{s.full_sequence ?? '—'}</td>
                          <td className="px-3 py-1.5 tabular-nums">{s.total_length ?? '—'}</td>
                          <td className="px-3 py-1.5 tabular-nums">{s.ga_pct.toFixed(1)}%</td>
                          <td className="px-3 py-1.5 tabular-nums">{s.ct_pct.toFixed(1)}%</td>
                          <td className="px-3 py-1.5 tabular-nums">{s.mirror_identity.toFixed(1)}%</td>
                          <td className="px-3 py-1.5">
                            <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${s.is_perfect ? 'bg-red-100 text-red-700' : 'bg-gray-100 text-gray-500'}`}>
                              {s.is_perfect ? 'Perfect' : 'Imperfect'}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* Density Heatmap tab */}
          {detailTab === 'density' && (
            <div className="space-y-4">
              {/* Controls row */}
              <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4">
                <div className="flex flex-wrap items-center gap-3">
                  <select
                    className="border border-gray-200 rounded-lg px-3 py-2 text-sm bg-white focus:border-indigo-400 focus:outline-none"
                    value={densityChromosome}
                    onChange={(e) => setDensityChromosome(e.target.value)}
                  >
                    {chrSummary?.map((c) => (
                      <option key={c.seq_id} value={c.seq_id}>
                        {c.chromosome_name ?? c.seq_id} ({c.total_sites.toLocaleString()} sites)
                      </option>
                    ))}
                  </select>

                  <select
                    className="border border-gray-200 rounded-lg px-3 py-2 text-sm bg-white focus:border-indigo-400 focus:outline-none"
                    value={windowSize}
                    onChange={(e) => setWindowSize(Number(e.target.value))}
                  >
                    {WINDOW_SIZES.map((ws) => (
                      <option key={ws.value} value={ws.value}>{ws.label} windows</option>
                    ))}
                  </select>

                  <div className="ml-auto flex items-center gap-1 bg-slate-100 rounded-lg p-1">
                    {(['heatmap', 'manhattan'] as const).map((mode) => (
                      <button
                        key={mode}
                        onClick={() => setDensityView(mode)}
                        className={`px-3 py-1 rounded-md text-xs font-medium transition-all ${
                          densityView === mode
                            ? 'bg-white shadow text-indigo-700'
                            : 'text-gray-500 hover:text-gray-700'
                        }`}
                      >
                        {mode === 'heatmap' ? 'Heatmap' : 'Manhattan'}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Loading state */}
              {isLoadingWindows && (
                <div className="flex items-center justify-center py-12">
                  <div className="w-7 h-7 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
                </div>
              )}

              {/* Heatmap/Manhattan view */}
              {windows && windows.length > 0 && (
                <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
                  <div className="flex items-center justify-between mb-3">
                    <div>
                      <p className="text-sm font-semibold text-gray-700">
                        {chrSummary?.find((c) => c.seq_id === densityChromosome)?.chromosome_name ?? densityChromosome}
                      </p>
                      <p className="text-xs text-gray-400">
                        {windows.length.toLocaleString()} windows · peak {maxDensity.toFixed(1)} sites/window
                      </p>
                    </div>
                    {densityView === 'heatmap' && (
                      <div className="flex items-center gap-2 text-xs text-gray-500">
                        <div className="w-20 h-3 rounded" style={{ background: 'linear-gradient(to right, #f3f4f6, #ef4444)' }} />
                        <span>0 → {maxDensity.toFixed(0)}</span>
                      </div>
                    )}
                  </div>

                  {densityView === 'heatmap' && (
                    <>
                      <div className="flex flex-wrap gap-px">
                        {windows.map((w) => (
                          <div
                            key={w.window_start}
                            title={`${(w.window_start / 1e6).toFixed(3)} Mb  |  ${w.perfect_sites} perfect / ${w.total_sites} total  |  density ${w.density.toFixed(1)}`}
                            style={{
                              width: 10,
                              height: 32,
                              backgroundColor: colorForDensity(w.density, maxDensity),
                              cursor: 'pointer',
                              borderRadius: 2,
                            }}
                          />
                        ))}
                      </div>
                      <p className="text-xs text-gray-400 mt-2">Hover over a tile to see position and density details.</p>
                    </>
                  )}

                  {densityView === 'manhattan' && (
                    <>
                      <ResponsiveContainer width="100%" height={280}>
                        <AreaChart
                          data={windows.map((w) => ({
                            pos: (w.window_start + w.window_end) / 2,
                            density: w.density,
                            perfect_sites: w.perfect_sites,
                            total_sites: w.total_sites,
                          }))}
                          margin={{ top: 4, right: 16, left: 0, bottom: 24 }}
                        >
                          <defs>
                            <linearGradient id="manhattanGrad" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#6366f1" stopOpacity={0.8} />
                              <stop offset="95%" stopColor="#6366f1" stopOpacity={0.1} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} />
                          <XAxis
                            dataKey="pos"
                            type="number"
                            domain={['dataMin', 'dataMax']}
                            tickFormatter={(v: number) =>
                              v >= 1e6 ? `${(v / 1e6).toFixed(1)} Mb` : `${(v / 1000).toFixed(0)} kb`
                            }
                            tick={{ fontSize: 10 }}
                            label={{ value: 'Genomic position', position: 'insideBottom', offset: -12, fontSize: 11 }}
                          />
                          <YAxis
                            tick={{ fontSize: 10 }}
                            label={{ value: 'Site density', angle: -90, position: 'insideLeft', offset: 12, fontSize: 10 }}
                          />
                          <ReferenceLine
                            y={windows.reduce((s, w) => s + w.density, 0) / windows.length}
                            stroke="#f59e0b"
                            strokeDasharray="4 2"
                            label={{ value: 'mean', position: 'right', fontSize: 9, fill: '#f59e0b' }}
                          />
                          <Tooltip
                            formatter={(v: unknown, _: unknown, props: { payload?: { pos: number; perfect_sites: number; total_sites: number } }) => {
                              const row = props.payload
                              return [
                                `${(v as number).toFixed(2)}  (${row?.perfect_sites ?? '?'} perfect / ${row?.total_sites ?? '?'} total)`,
                                'Site density',
                              ]
                            }}
                            labelFormatter={(v: unknown) => {
                              const n = Number(v)
                              return isNaN(n) ? String(v) : n >= 1e6 ? `${(n / 1e6).toFixed(3)} Mb` : `${(n / 1000).toFixed(1)} kb`
                            }}
                          />
                          <Area
                            type="monotone"
                            dataKey="density"
                            stroke="#6366f1"
                            fill="url(#manhattanGrad)"
                            dot={false}
                            strokeWidth={1.5}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                      <p className="text-xs text-gray-400 mt-1">
                        Site density per {windowSize >= 1e6 ? `${windowSize / 1e6} Mb` : windowSize >= 1000 ? `${windowSize / 1000} kb` : `${windowSize} bp`} window along {densityChromosome}. Amber dashed line = mean density.
                      </p>
                    </>
                  )}
                </div>
              )}

              {windows && windows.length === 0 && !isLoadingWindows && (
                <div className="bg-gray-50 border border-gray-200 rounded-xl p-8 text-center text-gray-400 text-sm">
                  No density windows found for this chromosome at this window size.
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
