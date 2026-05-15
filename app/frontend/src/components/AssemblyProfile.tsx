// src/components/AssemblyProfile.tsx — F5: Per-Assembly Profile
import { useState, useCallback, useEffect, useMemo } from 'react'
import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ExternalLink } from 'lucide-react'
import { fetchAssemblies, fetchAssembly, fetchChromosomeSummary, fetchRegions } from '../api/queries'
import type { AssemblyListItem, AssemblyMetadata } from '../api/types'
import Combobox from './Combobox'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell, Legend,
} from 'recharts'

const LEVEL_COLORS: Record<string, string> = {
  Complete: '#10b981',
  'Complete Genome': '#10b981',
  Chromosome: '#6366f1',
  Scaffold: '#f59e0b',
  Contig: '#ef4444',
}

type MetadataItem = {
  label: string
  rawValue: unknown
  value: ReactNode
}

function levelColor(level: string | null) {
  return LEVEL_COLORS[level ?? ''] ?? '#94a3b8'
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
  const hdnaSites = metadata.hdna_count ?? 0
  const totalSites = metadata.total_sites ?? 0
  const nonHdnaSites = Math.max(totalSites - hdnaSites, 0)
  const genomeMb = metadata.total_length != null ? metadata.total_length / 1_000_000 : null
  const hdnaPerMb = genomeMb && genomeMb > 0 ? hdnaSites / genomeMb : null
  const totalSitesPerMb = genomeMb && genomeMb > 0 ? totalSites / genomeMb : null
  const prevalence = metadata.hdna_prevalence ?? 0
  const compositionData = [{ label: 'Sites', hdnaSites, nonHdnaSites }]
  const contextMetrics = [
    { label: 'H-DNA per Mb', value: hdnaPerMb != null ? hdnaPerMb.toLocaleString(undefined, { maximumFractionDigits: 1 }) : null },
    { label: 'Total sites per Mb', value: totalSitesPerMb != null ? totalSitesPerMb.toLocaleString(undefined, { maximumFractionDigits: 1 }) : null },
    { label: 'Scaffolds', value: formatInt(metadata.num_scaffolds) },
    { label: 'Contigs', value: formatInt(metadata.num_contigs) },
    { label: 'Scaffold N50', value: formatBp(metadata.scaffold_n50) },
    { label: 'Contig N50', value: formatBp(metadata.contig_n50) },
  ].filter((item) => hasMetadataValue(item.value))

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-gray-700 text-sm">Assembly-Level H-DNA Composition</h3>
          <p className="text-xs text-gray-400 mt-0.5">
            H-DNA signal summarized across the selected assembly, normalized when genome length is available.
          </p>
        </div>
        <div className="text-right">
          <div className="text-2xl font-semibold text-indigo-700 tabular-nums">{prevalence.toFixed(2)}%</div>
          <div className="text-xs text-gray-400">H-DNA prevalence</div>
        </div>
      </div>

      <ResponsiveContainer width="100%" height={96}>
        <BarChart data={compositionData} layout="vertical" margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
          <XAxis type="number" hide />
          <YAxis type="category" dataKey="label" hide />
          <Tooltip formatter={(value: unknown, name: unknown) => [Number(value).toLocaleString(), String(name)]} />
          <Legend verticalAlign="bottom" height={28} iconType="circle" />
          <Bar dataKey="hdnaSites" stackId="composition" name="H-DNA sites" fill="#4f46e5" radius={[6, 0, 0, 6]} />
          <Bar dataKey="nonHdnaSites" stackId="composition" name="Non-H-DNA sites" fill="#cbd5e1" radius={[0, 6, 6, 0]} />
        </BarChart>
      </ResponsiveContainer>

      <div className="h-2 bg-slate-100 rounded-full overflow-hidden" aria-label="H-DNA prevalence">
        <div className="h-full bg-indigo-600 rounded-full" style={{ width: `${Math.min(Math.max(prevalence, 0), 100)}%` }} />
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
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [debounceTimer, setDebounceTimer] = useState<ReturnType<typeof setTimeout> | null>(null)
  const [viewMode, setViewMode] = useState<'table' | 'chart'>('table')
  const [sortBy, setSortBy] = useState<'hdna_prevalence' | 'total_sites' | 'hdna_count'>('hdna_prevalence')
  const [seqId, setSeqId] = useState('')
  const [isHdna, setIsHdna] = useState<string>('')
  const [minArm, setMinArm] = useState('')
  const [cursor, setCursor] = useState<number | undefined>()
  const [history, setHistory] = useState<number[]>([])

  const handleSearchChange = useCallback((val: string) => {
    setSearch(val)
    if (debounceTimer) clearTimeout(debounceTimer)
    const t = setTimeout(() => setDebouncedSearch(val), 350)
    setDebounceTimer(t)
  }, [debounceTimer])

  const { data: assemblies, isLoading } = useQuery({
    queryKey: ['assemblies', debouncedSearch],
    queryFn: () => fetchAssemblies(debouncedSearch, 200),
  })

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

  useEffect(() => {
    setSeqId('')
    setIsHdna('')
    setMinArm('')
    resetSiteCursor()
  }, [selected, resetSiteCursor])

  const regionParams = useMemo(() => ({
    assembly: selected,
    seq_id: seqId || undefined,
    is_hdna: isHdna !== '' ? Number(isHdna) : undefined,
    min_arm: minArm !== '' ? Number(minArm) : undefined,
    limit: 50,
    cursor,
  }), [selected, seqId, isHdna, minArm, cursor])

  const { data: regions, isLoading: isLoadingRegions, isFetching: isFetchingRegions } = useQuery({
    queryKey: ['assembly-regions', regionParams],
    queryFn: () => fetchRegions(regionParams),
    enabled: !!selected,
  })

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
      { label: 'H-DNA Sites', rawValue: metadata.hdna_count, value: formatInt(metadata.hdna_count) },
      { label: 'Total Mirror Repeat Sites', rawValue: metadata.total_sites, value: formatInt(metadata.total_sites) },
      { label: 'H-DNA Prevalence', rawValue: metadata.hdna_prevalence, value: formatPercent(metadata.hdna_prevalence) },
      { label: 'Metadata Fetched', rawValue: metadata.fetched_at, value: formatDate(metadata.fetched_at) },
    ]
    return items.filter((item) => hasMetadataValue(item.rawValue) && hasMetadataValue(item.value))
  }, [metadata])

  return (
    <div className="space-y-5">
      {!selected && (
        <>
          <div className="flex flex-wrap gap-3 items-center">
            <input
              className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-80 focus:border-indigo-400 focus:outline-none"
              placeholder="Search accession or organism name…"
              value={search}
              onChange={(e) => handleSearchChange(e.target.value)}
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
                    {['Accession', 'Organism', 'Level', 'Total Sites', 'H-DNA Sites', 'H-DNA %'].map((h) => (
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
                          ? <span className="text-gray-800">{a.organism_name}</span>
                          : <span className="inline-flex items-center gap-1 text-xs text-amber-600 bg-amber-50 rounded-full px-2 py-0.5">Pending</span>
                        }
                      </td>
                      <td className="px-4 py-2 text-gray-500 text-xs">{a.assembly_level ?? '—'}</td>
                      <td className="px-4 py-2 tabular-nums">{a.total_sites.toLocaleString()}</td>
                      <td className="px-4 py-2 tabular-nums font-medium">{a.hdna_count.toLocaleString()}</td>
                      <td className="px-4 py-2 tabular-nums">{a.hdna_prevalence.toFixed(2)}%</td>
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
                    Click a bar to open that assembly's detailed profile. Color indicates assembly level.
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-500">
                  <span>Sort by:</span>
                  {([['hdna_prevalence', 'H-DNA %'], ['total_sites', 'Total Sites'], ['hdna_count', 'H-DNA Count']] as const).map(([key, label]) => (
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

              {/* Legend */}
              <div className="flex flex-wrap gap-3 text-xs text-gray-500">
                {Object.entries(LEVEL_COLORS).map(([level, color]) => (
                  <span key={level} className="flex items-center gap-1">
                    <span className="inline-block w-2.5 h-2.5 rounded-sm" style={{ backgroundColor: color }} />
                    {level}
                  </span>
                ))}
                <span className="flex items-center gap-1">
                  <span className="inline-block w-2.5 h-2.5 rounded-sm bg-slate-400" />
                  Other
                </span>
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
                      sortBy === 'hdna_prevalence'
                        ? `${v.toFixed(0)}%`
                        : v >= 1e6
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
                      if (sortBy === 'hdna_prevalence')
                        return [`${(v as number).toFixed(2)}%  (${row.hdna_count.toLocaleString()} / ${row.total_sites.toLocaleString()})`, 'H-DNA %']
                      return [(v as number).toLocaleString(), sortBy === 'total_sites' ? 'Total Sites' : 'H-DNA Sites']
                    }}
                    labelFormatter={(_label: unknown, payload: readonly { payload?: AssemblyListItem }[]) => {
                      const row = payload?.[0]?.payload
                      return row ? `${row.organism_name ?? row.accession} (${row.accession})` : ''
                    }}
                  />
                  <Bar dataKey={sortBy} name="Value" radius={[0, 3, 3, 0]} cursor="pointer">
                    {chartData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={levelColor(entry.assembly_level)} />
                    ))}
                  </Bar>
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

          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 grid grid-cols-2 md:grid-cols-3 gap-4 text-sm">
            {metadataItems.map((item) => (
              <div key={item.label} className="flex flex-col min-w-0">
                <span className="text-xs text-gray-400 uppercase">{item.label}</span>
                <span className="font-medium text-gray-800 break-words">{item.value}</span>
              </div>
            ))}
          </div>

          <AssemblyLevelVisualization metadata={metadata} />

          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="font-semibold text-gray-700 text-sm">H-DNA and Mirror Repeat Rows</h3>
                <p className="text-xs text-gray-400 mt-0.5">
                  Browse the underlying sites for this assembly with chromosome, H-DNA class, and arm-length filters.
                </p>
              </div>
              {regions && (
                <p className="text-xs text-gray-400">
                  Showing {regions.returned} rows {isFetchingRegions ? <span className="text-indigo-400">· refreshing…</span> : ''}
                </p>
              )}
            </div>

            <div className="flex flex-wrap gap-3 items-center">
              <Combobox
                className="w-60"
                placeholder="All chromosomes"
                value={seqId}
                onChange={(v) => { setSeqId(v); resetSiteCursor() }}
                options={[
                  ...(chrSummary?.map((c) => ({
                    value: c.seq_id,
                    label: c.chromosome_name ?? c.seq_id,
                    sublabel: `${c.total_sites.toLocaleString()} sites`,
                  })) ?? []),
                ]}
              />

              <select
                className="border border-gray-200 rounded-lg px-3 py-2 text-sm bg-white focus:border-indigo-400 focus:outline-none"
                value={isHdna}
                onChange={(e) => { setIsHdna(e.target.value); resetSiteCursor() }}
              >
                <option value="">H-DNA: All</option>
                <option value="1">H-DNA only</option>
                <option value="0">Mirror repeats only</option>
              </select>

              <input
                type="number"
                min={0}
                className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-36 focus:border-indigo-400 focus:outline-none"
                placeholder="Min arm (bp)"
                value={minArm}
                onChange={(e) => { setMinArm(e.target.value); resetSiteCursor() }}
              />

              <div className="ml-auto flex gap-2">
                <button
                  className="px-3 py-1.5 rounded-lg border text-sm disabled:opacity-40 hover:bg-gray-50"
                  onClick={handlePrevSites}
                  disabled={history.length === 0}
                >
                  ← Prev
                </button>
                <button
                  className="px-3 py-1.5 rounded-lg border text-sm disabled:opacity-40 hover:bg-gray-50"
                  onClick={handleNextSites}
                  disabled={!regions?.next_cursor}
                >
                  Next →
                </button>
              </div>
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
                      {['ID', 'Sequence ID', 'Start', 'End', 'Arm bp', 'Spacer bp', 'Arm Sequence', 'GA %', 'GT %', 'AT %', 'Class'].map((h) => (
                        <th key={h} className="px-3 py-2 text-left font-semibold whitespace-nowrap">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {regions.items.map((s, i) => (
                      <tr key={s.id} className={`border-t hover:bg-indigo-50/40 ${i % 2 ? 'bg-gray-50/50' : ''}`}>
                        <td className="px-3 py-1.5 text-gray-400 font-mono">{s.id}</td>
                        <td className="px-3 py-1.5 font-mono text-gray-700">{s.chromosome_name ?? s.seq_id}</td>
                        <td className="px-3 py-1.5 tabular-nums">{s.start.toLocaleString()}</td>
                        <td className="px-3 py-1.5 tabular-nums">{s.end.toLocaleString()}</td>
                        <td className="px-3 py-1.5 tabular-nums font-medium">{s.arm_length}</td>
                        <td className="px-3 py-1.5 tabular-nums">{s.spacer_length}</td>
                        <td className="px-3 py-1.5 font-mono text-indigo-700 max-w-[220px] truncate">{s.arm_sequence}</td>
                        <td className="px-3 py-1.5 tabular-nums">{(s.ga_proportion * 100).toFixed(1)}%</td>
                        <td className="px-3 py-1.5 tabular-nums">{(s.gt_proportion * 100).toFixed(1)}%</td>
                        <td className="px-3 py-1.5 tabular-nums">{(s.at_proportion * 100).toFixed(1)}%</td>
                        <td className="px-3 py-1.5">
                          <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${s.is_hdna ? 'bg-red-100 text-red-700' : 'bg-gray-100 text-gray-500'}`}>
                            {s.is_hdna ? 'H-DNA' : 'Mirror repeat'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
