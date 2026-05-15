// src/components/DensityHeatmap.tsx — F2: Density Heatmap per chromosome
import { useState, useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Database } from 'lucide-react'
import { fetchAssemblies, fetchDensityWindows, fetchChromosomeSummary } from '../api/queries'
import type { ChromosomeSummary } from '../api/types'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell,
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

const WINDOW_SIZES = [
  { label: '1 kb', value: 1000 },
  { label: '100 kb', value: 100000 },
  { label: '1 Mb', value: 1000000 },
]

function ChromosomeOverview({
  chrSummary,
  onSelect,
}: {
  chrSummary: ChromosomeSummary[]
  onSelect: (seqId: string) => void
}) {
  const sorted = [...chrSummary].sort((a, b) => b.hdna_pct - a.hdna_pct)
  const maxPct = Math.max(...sorted.map((c) => c.hdna_pct))

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-3">
      <div>
        <h3 className="font-semibold text-gray-700 text-sm">Genome-Wide H-DNA Density Overview</h3>
        <p className="text-xs text-gray-400 mt-0.5">
          H-DNA prevalence (%) per chromosome — sorted by density. Click a bar to drill into that chromosome's window heatmap.
        </p>
      </div>
      <ResponsiveContainer width="100%" height={Math.max(200, sorted.length * 22)}>
        <BarChart
          data={sorted}
          layout="vertical"
          margin={{ top: 4, right: 64, left: 8, bottom: 4 }}
          onClick={(e) => {
            const row = (e as { activePayload?: Array<{ payload?: ChromosomeSummary }> } | undefined)
              ?.activePayload?.[0]?.payload
            if (row) {
              onSelect(row.seq_id)
            }
          }}
        >
          <CartesianGrid strokeDasharray="3 3" horizontal={false} />
          <XAxis
            type="number"
            domain={[0, Math.ceil(maxPct * 1.1)]}
            tickFormatter={(v) => `${v.toFixed(0)}%`}
            tick={{ fontSize: 10 }}
          />
          <YAxis
            type="category"
            dataKey="chromosome_name"
            tick={{ fontSize: 9 }}
            width={80}
            tickFormatter={(v: string | null, index: number) =>
              v ?? sorted[index]?.seq_id ?? ''
            }
          />
          <Tooltip
            formatter={(v: unknown, _name: unknown, props: { payload?: ChromosomeSummary }) => {
              const row = props.payload
              if (!row) return [String(v), '']
              return [
                `${(v as number).toFixed(2)}%  (${row.hdna_sites.toLocaleString()} H-DNA / ${row.total_sites.toLocaleString()} total)`,
                'H-DNA prevalence',
              ]
            }}
            labelFormatter={(_label: unknown, payload: readonly { payload?: ChromosomeSummary }[]) => {
              const row = payload?.[0]?.payload
              return row ? (row.chromosome_name ?? row.seq_id) : ''
            }}
          />
          <Bar dataKey="hdna_pct" name="H-DNA %" radius={[0, 3, 3, 0]} cursor="pointer">
            {sorted.map((entry, index) => (
              <Cell
                key={`cell-${index}`}
                fill={`hsl(${240 - Math.round((entry.hdna_pct / maxPct) * 120)}, 70%, 55%)`}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <p className="text-xs text-gray-400">Click any bar to open that chromosome's window-level heatmap.</p>
    </div>
  )
}

export default function DensityHeatmap() {
  const [assembly, setAssembly] = useState('')
  const [assemblySearch, setAssemblySearch] = useState('')
  const [debouncedAsmSearch, setDebouncedAsmSearch] = useState('')
  const [asmTimer, setAsmTimer] = useState<ReturnType<typeof setTimeout> | null>(null)
  const [seqId, setSeqId] = useState('')
  const [windowSize, setWindowSize] = useState(100000)
  const [densityView, setDensityView] = useState<'heatmap' | 'manhattan'>('heatmap')

  const handleAsmSearch = useCallback((val: string) => {
    setAssemblySearch(val)
    if (asmTimer) clearTimeout(asmTimer)
    const t = setTimeout(() => setDebouncedAsmSearch(val), 350)
    setAsmTimer(t)
  }, [asmTimer])

  const { data: assemblies } = useQuery({
    queryKey: ['assemblies', debouncedAsmSearch],
    queryFn: () => fetchAssemblies(debouncedAsmSearch, 100),
  })

  const { data: chrSummary } = useQuery({
    queryKey: ['chrSummary', assembly],
    queryFn: () => fetchChromosomeSummary(assembly),
    enabled: !!assembly,
  })

  const { data: windows, isLoading } = useQuery({
    queryKey: ['densityWindows', assembly, seqId, windowSize],
    queryFn: () => fetchDensityWindows({ assembly, seq_id: seqId || undefined, window_size: windowSize }),
    enabled: !!assembly && !!seqId,
  })

  const maxDensity = windows ? Math.max(...windows.map((w) => w.hdna_density)) : 1

  return (
    <div className="space-y-5">

      <div className="flex flex-wrap gap-3">
        <input
          className="border rounded-lg px-3 py-2 text-sm w-60"
          placeholder="Search assembly…"
          value={assemblySearch}
          onChange={(e) => handleAsmSearch(e.target.value)}
        />
        <select
          className="border rounded-lg px-3 py-2 text-sm"
          value={assembly}
          onChange={(e) => { setAssembly(e.target.value); setSeqId('') }}
        >
          <option value="">Select assembly…</option>
          {assemblies?.map((a) => (
            <option key={a.accession} value={a.accession}>
              {a.accession}{a.organism_name ? ` — ${a.organism_name}` : ''}
            </option>
          ))}
        </select>

        <select
          className="border rounded-lg px-3 py-2 text-sm"
          value={seqId}
          onChange={(e) => setSeqId(e.target.value)}
          disabled={!assembly}
        >
          <option value="">Select chromosome…</option>
          {chrSummary?.map((c) => (
            <option key={c.seq_id} value={c.seq_id}>
              {c.chromosome_name ?? c.seq_id} ({c.total_sites.toLocaleString()} sites)
            </option>
          ))}
        </select>

        <select
          className="border rounded-lg px-3 py-2 text-sm"
          value={windowSize}
          onChange={(e) => setWindowSize(Number(e.target.value))}
        >
          {WINDOW_SIZES.map((ws) => (
            <option key={ws.value} value={ws.value}>{ws.label} windows</option>
          ))}
        </select>
      </div>

      {!assembly && (
        <div className="flex flex-col items-center justify-center text-center py-16 text-gray-400 bg-white rounded-xl border border-dashed border-gray-200">
          <Database size={32} className="mb-3 text-gray-300" />
          <p className="font-medium text-gray-500">Select an assembly and chromosome to view density</p>
          <p className="text-xs mt-1">The heatmap shows H-DNA site density across genomic windows</p>
        </div>
      )}

      {assembly && !seqId && chrSummary && chrSummary.length > 0 && (
        <ChromosomeOverview chrSummary={chrSummary} onSelect={setSeqId} />
      )}

      {isLoading && seqId && (
        <div className="flex items-center justify-center py-12">
          <div className="w-7 h-7 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
        </div>
      )}

      {windows && windows.length > 0 && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <p className="text-sm font-semibold text-gray-700">{seqId}</p>
              <p className="text-xs text-gray-400">{windows.length.toLocaleString()} windows · peak {maxDensity.toFixed(1)} H-DNA sites/window</p>
            </div>
            <div className="flex items-center gap-3">
              {/* View toggle */}
              <div className="flex items-center gap-1 bg-slate-100 rounded-lg p-1">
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
              {densityView === 'heatmap' && (
                <div className="flex items-center gap-2 text-xs text-gray-500">
                  <div className="w-20 h-3 rounded" style={{ background: 'linear-gradient(to right, #f3f4f6, #ef4444)' }} />
                  <span>0 → {maxDensity.toFixed(0)}</span>
                </div>
              )}
            </div>
          </div>

          {densityView === 'heatmap' && (
            <>
              <div className="flex flex-wrap gap-px">
                {windows.map((w) => (
                  <div
                    key={w.window_start}
                    title={`${(w.window_start / 1e6).toFixed(3)} Mb  |  ${w.hdna_sites} H-DNA / ${w.total_sites} total  |  density ${w.hdna_density.toFixed(1)}`}
                    style={{
                      width: 10,
                      height: 32,
                      backgroundColor: colorForDensity(w.hdna_density, maxDensity),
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
                    density: w.hdna_density,
                    hdna_sites: w.hdna_sites,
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
                    label={{ value: 'H-DNA density', angle: -90, position: 'insideLeft', offset: 12, fontSize: 10 }}
                  />
                  <ReferenceLine
                    y={windows.reduce((s, w) => s + w.hdna_density, 0) / windows.length}
                    stroke="#f59e0b"
                    strokeDasharray="4 2"
                    label={{ value: 'mean', position: 'right', fontSize: 9, fill: '#f59e0b' }}
                  />
                  <Tooltip
                    formatter={(v: unknown, _: unknown, props: { payload?: { pos: number; hdna_sites: number; total_sites: number } }) => {
                      const row = props.payload
                      return [
                        `${(v as number).toFixed(2)}  (${row?.hdna_sites ?? '?'} H-DNA / ${row?.total_sites ?? '?'} total)`,
                        'H-DNA density',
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
                H-DNA density per {windowSize >= 1e6 ? `${windowSize / 1e6} Mb` : windowSize >= 1000 ? `${windowSize / 1000} kb` : `${windowSize} bp`} window along {seqId}. Amber dashed line = mean density.
              </p>
            </>
          )}
        </div>
      )}

      {windows && windows.length === 0 && seqId && (
        <div className="bg-gray-50 border border-gray-200 rounded-xl p-8 text-center text-gray-400 text-sm">
          No density windows found for this chromosome at this window size.
        </div>
      )}
    </div>
  )
}
