// src/components/TaxonomyExplorer.tsx
// Taxonomic filtering + composition visualization for the Assembly browser.
//   • cascading rank dropdowns (domain → genus) + free-text species
//   • a "composition" bar chart at a chosen rank, scoped by the active filters
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { X, FolderTree } from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell,
} from 'recharts'
import { fetchTaxonomyValues, fetchTaxonomySummary } from '../api/queries'
import { TAX_RANKS, type TaxRank } from '../api/types'

export type TaxFilters = Partial<Record<TaxRank, string>>

// Ranks offered as cascading dropdowns (species is free-text — too many values).
const SELECT_RANKS: TaxRank[] = ['domain', 'kingdom', 'phylum', 'class', 'order', 'family', 'genus']
const RANK_LABEL: Record<TaxRank, string> = {
  domain: 'Domain', kingdom: 'Kingdom', phylum: 'Phylum', class: 'Class',
  order: 'Order', family: 'Family', genus: 'Genus', species: 'Species',
}
const DOMAIN_COLORS: Record<string, string> = {
  Bacteria: '#4f46e5', Viruses: '#ef4444', Eukaryota: '#10b981', Archaea: '#f59e0b',
}
const BAR_COLORS = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#14b8a6', '#6366f1', '#f97316']

// Scope passed to a rank's value query = only the strictly-higher selected ranks.
function higherScope(filters: TaxFilters, rank: TaxRank): TaxFilters {
  const idx = TAX_RANKS.indexOf(rank)
  const out: TaxFilters = {}
  for (const r of TAX_RANKS) {
    if (TAX_RANKS.indexOf(r) < idx && filters[r]) out[r] = filters[r]
  }
  return out
}

function RankSelect({
  rank, filters, onPick,
}: { rank: TaxRank; filters: TaxFilters; onPick: (v: string) => void }) {
  const scope = higherScope(filters, rank)
  const { data: values } = useQuery({
    queryKey: ['taxValues', rank, scope],
    queryFn: () => fetchTaxonomyValues(rank, '', scope),
  })
  return (
    <label className="flex flex-col gap-1 text-xs">
      <span className="font-medium text-gray-500">{RANK_LABEL[rank]}</span>
      <select
        className="border border-gray-200 rounded-lg px-2 py-1.5 bg-white text-gray-700 min-w-[8rem] focus:border-indigo-400 focus:outline-none"
        value={filters[rank] ?? ''}
        onChange={(e) => onPick(e.target.value)}
      >
        <option value="">All</option>
        {(values ?? []).map((v) => <option key={v} value={v}>{v}</option>)}
      </select>
    </label>
  )
}

export default function TaxonomyExplorer({
  value, onChange,
}: { value: TaxFilters; onChange: (next: TaxFilters) => void }) {
  const [vizRank, setVizRank] = useState<TaxRank>('phylum')
  const [metric, setMetric] = useState<'assembly_count' | 'total_sites'>('assembly_count')
  const [topN, setTopN] = useState(20)

  // Setting a rank clears every lower rank (they may no longer be valid children).
  const setRank = (rank: TaxRank, v: string) => {
    const next: TaxFilters = {}
    const idx = TAX_RANKS.indexOf(rank)
    for (const r of TAX_RANKS) {
      if (TAX_RANKS.indexOf(r) < idx && value[r]) next[r] = value[r]
    }
    if (v) next[rank] = v
    onChange(next)
  }

  const { data: summary } = useQuery({
    queryKey: ['taxSummary', vizRank, value, topN],
    queryFn: () => fetchTaxonomySummary(vizRank, value, topN),
  })

  // Highest bar on top: backend returns descending; Recharts vertical layout
  // renders the FIRST item at the top, so keep descending order (no reverse).
  const chartData = useMemo(
    () => (summary ?? []).slice(0, topN).map((s) => ({
      taxon: s.taxon.length > 26 ? s.taxon.slice(0, 25) + '…' : s.taxon,
      full: s.taxon,
      assembly_count: s.assembly_count,
      total_sites: s.total_sites,
    })),
    [summary, topN],
  )

  const activeChips = TAX_RANKS.filter((r) => value[r])

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4 space-y-4">
      <div className="flex items-center gap-2">
        <FolderTree size={16} className="text-indigo-600" />
        <h3 className="text-sm font-semibold text-gray-700">Taxonomic filter &amp; composition</h3>
        {activeChips.length > 0 && (
          <button
            type="button"
            onClick={() => onChange({})}
            className="ml-auto text-xs text-gray-400 hover:text-indigo-600 inline-flex items-center gap-1"
          >
            <X size={12} /> Clear all
          </button>
        )}
      </div>

      {/* Cascading rank dropdowns */}
      <div className="flex flex-wrap gap-3 items-end">
        {SELECT_RANKS.map((r) => (
          <RankSelect key={r} rank={r} filters={value} onPick={(v) => setRank(r, v)} />
        ))}
        <label className="flex flex-col gap-1 text-xs">
          <span className="font-medium text-gray-500">Species</span>
          <input
            type="text"
            placeholder="exact name"
            className="border border-gray-200 rounded-lg px-2 py-1.5 bg-white text-gray-700 min-w-[10rem] focus:border-indigo-400 focus:outline-none"
            value={value.species ?? ''}
            onChange={(e) => onChange({ ...value, species: e.target.value || undefined })}
          />
        </label>
      </div>

      {/* Active filter chips */}
      {activeChips.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {activeChips.map((r) => (
            <span key={r} className="inline-flex items-center gap-1 bg-indigo-50 text-indigo-700 rounded-full px-2 py-0.5 text-xs">
              <span className="text-indigo-400">{RANK_LABEL[r]}:</span> {value[r]}
              <button type="button" onClick={() => onChange({ ...value, [r]: undefined })} className="hover:text-indigo-900">
                <X size={11} />
              </button>
            </span>
          ))}
        </div>
      )}

      {/* Composition chart */}
      <div className="border-t border-gray-100 pt-3">
        <div className="flex items-center gap-3 mb-2 flex-wrap">
          <span className="text-xs font-medium text-gray-500">Composition by</span>
          <select
            className="border border-gray-200 rounded-lg px-2 py-1 text-xs bg-white"
            value={vizRank}
            onChange={(e) => setVizRank(e.target.value as TaxRank)}
          >
            {TAX_RANKS.map((r) => <option key={r} value={r}>{RANK_LABEL[r]}</option>)}
          </select>
          <div className="flex gap-1 bg-slate-100 rounded-lg p-0.5">
            {([['assembly_count', 'Assemblies'], ['total_sites', 'Sites']] as const).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setMetric(k)}
                className={`px-2.5 py-1 rounded-md text-xs font-medium transition ${
                  metric === k ? 'bg-white shadow-sm text-indigo-700' : 'text-gray-500'
                }`}
              >{lbl}</button>
            ))}
          </div>
          <label className="flex items-center gap-1 text-xs text-gray-500">
            Top
            <select
              className="border border-gray-200 rounded-md px-1.5 py-1 text-xs bg-white"
              value={topN}
              onChange={(e) => setTopN(Number(e.target.value))}
            >
              {[10, 20, 30, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        </div>
        {chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height={Math.max(220, chartData.length * 22)}>
            <BarChart data={chartData} layout="vertical" margin={{ top: 4, right: 24, left: 4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis
                type="number"
                tick={{ fontSize: 10 }}
                tickFormatter={(v: number) => v >= 1e6 ? `${(v / 1e6).toFixed(0)}M` : v >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(v)}
              />
              <YAxis type="category" dataKey="taxon" width={150} tick={{ fontSize: 9 }} tickLine={false} />
              <Tooltip
                formatter={(v: unknown) => [typeof v === 'number' ? v.toLocaleString() : String(v), metric === 'total_sites' ? 'Sites' : 'Assemblies']}
                labelFormatter={(_l, p) => (p && p[0] ? p[0].payload.full : '')}
              />
              <Bar dataKey={metric} radius={[0, 3, 3, 0]}>
                {chartData.map((d, i) => (
                  <Cell key={i} fill={DOMAIN_COLORS[d.full] ?? BAR_COLORS[i % BAR_COLORS.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="h-32 flex items-center justify-center text-gray-300 text-sm">No taxa for this selection.</div>
        )}
      </div>
    </div>
  )
}
