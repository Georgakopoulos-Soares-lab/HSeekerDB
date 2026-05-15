// src/components/StatsDashboard.tsx — F7: Global Statistics Overview
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { AlertCircle, RefreshCw } from 'lucide-react'
import { fetchGlobalStats, fetchArmLengthBins, fetchSpacerLengthBins } from '../api/queries'
import type { ArmLengthBin } from '../api/types'
import {
  ComposedChart, BarChart, Bar, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
  AreaChart, Area, ReferenceLine,
} from 'recharts'

function StatCard({
  label, value, sub, accent = false,
}: { label: string; value: string | number; sub?: string; accent?: boolean }) {
  return (
    <div className={`bg-white rounded-xl shadow-sm border p-4 flex flex-col gap-1 ${accent ? 'border-indigo-200 bg-indigo-50' : 'border-gray-100'}`}>
      <span className="text-xs font-medium text-gray-500 uppercase tracking-wide">{label}</span>
      <span className={`text-2xl font-bold ${accent ? 'text-indigo-700' : 'text-gray-800'}`}>{value}</span>
      {sub && <span className="text-xs text-gray-400">{sub}</span>}
    </div>
  )
}

function Spinner() {
  return (
    <div className="flex items-center justify-center p-16">
      <div className="w-8 h-8 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
    </div>
  )
}

function ApiUnavailable({ onRetry, isRetrying }: { onRetry: () => void; isRetrying: boolean }) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-amber-200 p-6 max-w-2xl">
      <div className="flex items-start gap-3">
        <AlertCircle className="text-amber-500 shrink-0 mt-0.5" size={22} />
        <div className="space-y-3">
          <div>
            <h3 className="font-semibold text-gray-800">Database API unavailable</h3>
            <p className="text-sm text-gray-500 mt-1">
              The interface loaded, but the dashboard data endpoint did not respond. Start the FastAPI server on port 8000, then retry.
            </p>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-60"
            disabled={isRetrying}
          >
            <RefreshCw size={15} className={isRetrying ? 'animate-spin' : ''} />
            Retry
          </button>
        </div>
      </div>
    </div>
  )
}

export default function StatsDashboard() {
  const [armView, setArmView] = useState<'histogram' | 'distribution'>('histogram')

  const {
    data: stats,
    isLoading: statsLoading,
    isError: statsError,
    isFetching: statsFetching,
    refetch: refetchStats,
  } = useQuery({
    queryKey: ['globalStats'],
    queryFn: fetchGlobalStats,
  })
  const { data: armBins } = useQuery({
    queryKey: ['armBins', 10],
    queryFn: () => fetchArmLengthBins(10),
  })
  // Fine-resolution bins for the distribution (violin) view
  const { data: armBinsFine } = useQuery({
    queryKey: ['armBins', 1],
    queryFn: () => fetchArmLengthBins(1),
    enabled: armView === 'distribution',
  })
  const { data: spacerBins } = useQuery({
    queryKey: ['spacerBins'],
    queryFn: fetchSpacerLengthBins,
  })

  if (statsLoading) return <Spinner />
  if (statsError || !stats) {
    return <ApiUnavailable onRetry={() => { void refetchStats() }} isRetrying={statsFetching} />
  }

  const nonHdnaPct = (100 - stats.hdna_prevalence).toFixed(2)
  const armBinsWithPct = armBins?.map(b => ({ ...b, hdna_pct: +(b.hdna_fraction * 100).toFixed(1) }))

  // Build butterfly density data for distribution view
  const violinData = (() => {
    if (!armBinsFine) return null
    const totalHdna = armBinsFine.reduce((s, b) => s + b.hdna_count, 0)
    const totalNon = armBinsFine.reduce((s, b) => s + b.non_hdna_count, 0)
    if (!totalHdna || !totalNon) return null
    // Apply simple box-car smoothing (window=5) for a cleaner curve
    const smooth = (arr: number[], w = 5) =>
      arr.map((_, i) => {
        const half = Math.floor(w / 2)
        const slice = arr.slice(Math.max(0, i - half), Math.min(arr.length, i + half + 1))
        return slice.reduce((a, b) => a + b, 0) / slice.length
      })
    const hdnaRaw = armBinsFine.map((b) => b.hdna_count / totalHdna)
    const nonRaw = armBinsFine.map((b) => b.non_hdna_count / totalNon)
    const hdnaSmooth = smooth(hdnaRaw)
    const nonSmooth = smooth(nonRaw)
    return armBinsFine.map((b, i) => ({
      arm_length: b.arm_length,
      hdna: +hdnaSmooth[i].toFixed(6),
      non_hdna: +(-nonSmooth[i]).toFixed(6),
    }))
  })()

  // Compute quartiles from fine bins for box overlay
  const boxStats = (() => {
    if (!armBinsFine) return null
    const computeQ = (bins: ArmLengthBin[], key: 'hdna_count' | 'non_hdna_count') => {
      const total = bins.reduce((s, b) => s + b[key], 0)
      if (!total) return null
      let cum = 0
      let q1: number | null = null, median: number | null = null, q3: number | null = null
      for (const b of bins) {
        cum += b[key]
        const pct = cum / total
        if (q1 === null && pct >= 0.25) q1 = b.arm_length
        if (median === null && pct >= 0.5) median = b.arm_length
        if (q3 === null && pct >= 0.75) q3 = b.arm_length
      }
      return { q1: q1 ?? 0, median: median ?? 0, q3: q3 ?? 0 }
    }
    return {
      hdna: computeQ(armBinsFine, 'hdna_count'),
      non: computeQ(armBinsFine, 'non_hdna_count'),
    }
  })()

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Total Mirror Repeat Sites" value={stats.total_sites.toLocaleString()} accent sub="across all assemblies" />
        <StatCard label="H-DNA Sites" value={stats.hdna_sites.toLocaleString()} accent sub={`${stats.hdna_prevalence.toFixed(2)}% of all sites`} />
        <StatCard label="Assemblies" value={stats.unique_assemblies.toLocaleString()} sub="unique NCBI GCA accessions" />
        <StatCard label="Sequences" value={stats.unique_chromosomes.toLocaleString()} sub="unique chromosome/scaffold IDs" />
        <StatCard label="Arm Length (mean)" value={`${stats.arm_length_mean.toFixed(1)} bp`} sub={`median ${stats.arm_length_median.toFixed(0)} bp, max ${stats.arm_length_max.toLocaleString()} bp`} />
        <StatCard label="Arm Length (min)" value={`${stats.arm_length_min} bp`} />
        <StatCard label="Spacer Length (mean)" value={`${stats.spacer_length_mean.toFixed(2)} bp`} />
        <StatCard label="Non-H-DNA Sites" value={stats.non_hdna_sites.toLocaleString()} sub={`${nonHdnaPct}% of all sites`} />
      </div>

      {/* Arm length distribution — full width */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4">
        <div className="flex items-center justify-between mb-1">
          <h3 className="font-semibold text-gray-700 text-sm">Arm Length Distribution</h3>
          <div className="flex items-center gap-1 bg-slate-100 rounded-lg p-1">
            {(['histogram', 'distribution'] as const).map((mode) => (
              <button
                key={mode}
                onClick={() => setArmView(mode)}
                className={`px-3 py-1 rounded-md text-xs font-medium transition-all ${
                  armView === mode
                    ? 'bg-white shadow text-indigo-700'
                    : 'text-gray-500 hover:text-gray-700'
                }`}
              >
                {mode === 'histogram' ? 'Histogram' : 'Distribution'}
              </button>
            ))}
          </div>
        </div>

        {armView === 'histogram' && (
          <>
            <p className="text-xs text-gray-400 mb-3">
              Site counts by arm length (10 bp bins) with H-DNA classification breakdown. Amber line shows H-DNA prevalence (%) at each arm length — right axis.
            </p>
            {armBinsWithPct ? (
              <ResponsiveContainer width="100%" height={300}>
                <ComposedChart data={armBinsWithPct} margin={{ top: 4, right: 56, left: 0, bottom: 24 }} barCategoryGap="20%">
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="arm_length"
                    tick={{ fontSize: 10 }}
                    label={{ value: 'Arm length (bp)', position: 'insideBottom', offset: -12, fontSize: 11 }}
                  />
                  <YAxis
                    yAxisId="left"
                    tick={{ fontSize: 10 }}
                    width={52}
                    tickFormatter={(v) => v >= 1e6 ? `${(v/1e6).toFixed(1)}M` : v >= 1000 ? `${(v/1000).toFixed(0)}k` : v}
                  />
                  <YAxis
                    yAxisId="right"
                    orientation="right"
                    domain={[0, 100]}
                    tick={{ fontSize: 10 }}
                    width={40}
                    tickFormatter={(v) => `${v}%`}
                  />
                  <Tooltip
                    formatter={(v: unknown, name: unknown) => {
                      if (name === 'H-DNA %') return [`${v}%`, name]
                      return [typeof v === 'number' ? v.toLocaleString() : String(v), String(name ?? '')]
                    }}
                    labelFormatter={(label) => `Arm length: ${label}–${Number(label) + 9} bp`}
                  />
                  <Legend verticalAlign="top" wrapperStyle={{ fontSize: 11, paddingBottom: 8 }} />
                  <Bar yAxisId="left" dataKey="non_hdna_count" name="Non-H-DNA" stackId="a" fill="#c7d2fe" />
                  <Bar yAxisId="left" dataKey="hdna_count" name="H-DNA" stackId="a" fill="#4f46e5" radius={[2, 2, 0, 0]} />
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="hdna_pct"
                    name="H-DNA %"
                    stroke="#f59e0b"
                    strokeWidth={2}
                    dot={false}
                    activeDot={{ r: 4 }}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            ) : <div className="h-48 flex items-center justify-center text-gray-300 text-sm">Loading…</div>}
          </>
        )}

        {armView === 'distribution' && (
          <>
            <p className="text-xs text-gray-400 mb-3">
              Normalized density curves (1 bp bins, smoothed) for H-DNA (indigo, above axis) vs non-H-DNA (slate, below axis). Dashed lines mark Q1, median, Q3 for each class.
            </p>
            {!violinData && (
              <div className="h-48 flex items-center justify-center">
                <div className="w-7 h-7 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
              </div>
            )}
            {violinData && (
              <ResponsiveContainer width="100%" height={320}>
                <AreaChart data={violinData} margin={{ top: 4, right: 16, left: 0, bottom: 24 }}>
                  <defs>
                    <linearGradient id="hdnaGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366f1" stopOpacity={0.8} />
                      <stop offset="95%" stopColor="#6366f1" stopOpacity={0.1} />
                    </linearGradient>
                    <linearGradient id="nonHdnaGrad" x1="0" y1="1" x2="0" y2="0">
                      <stop offset="5%" stopColor="#94a3b8" stopOpacity={0.7} />
                      <stop offset="95%" stopColor="#94a3b8" stopOpacity={0.1} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="arm_length"
                    type="number"
                    domain={[0, 'dataMax']}
                    tick={{ fontSize: 10 }}
                    label={{ value: 'Arm length (bp)', position: 'insideBottom', offset: -12, fontSize: 11 }}
                  />
                  <YAxis
                    tick={{ fontSize: 10 }}
                    tickFormatter={(v: number) => v === 0 ? '0' : `${(Math.abs(v) * 1000).toFixed(1)}‰`}
                    label={{ value: 'Relative density', angle: -90, position: 'insideLeft', offset: 14, fontSize: 10 }}
                  />
                  {/* Quartile reference lines */}
                  {boxStats?.hdna && [
                    { x: boxStats.hdna.q1, label: 'Q1', color: '#818cf8' },
                    { x: boxStats.hdna.median, label: 'Md', color: '#4f46e5' },
                    { x: boxStats.hdna.q3, label: 'Q3', color: '#818cf8' },
                  ].map(({ x, label, color }) => (
                    <ReferenceLine
                      key={`hdna-${label}`}
                      x={x}
                      stroke={color}
                      strokeDasharray="3 2"
                      label={{ value: label, position: 'insideTopLeft', fontSize: 8, fill: color }}
                    />
                  ))}
                  {boxStats?.non && [
                    { x: boxStats.non.q1, label: 'Q1', color: '#94a3b8' },
                    { x: boxStats.non.median, label: 'Md', color: '#64748b' },
                    { x: boxStats.non.q3, label: 'Q3', color: '#94a3b8' },
                  ].map(({ x, label, color }) => (
                    <ReferenceLine
                      key={`non-${label}`}
                      x={x}
                      stroke={color}
                      strokeDasharray="3 2"
                      label={{ value: label, position: 'insideBottomLeft', fontSize: 8, fill: color }}
                    />
                  ))}
                  <ReferenceLine y={0} stroke="#e2e8f0" strokeWidth={1} />
                  <Tooltip
                    formatter={(v: unknown, name: unknown) => [
                      `${(Math.abs(v as number) * 1000).toFixed(3)}‰`,
                      String(name ?? ''),
                    ]}
                    labelFormatter={(v: unknown) => `Arm length: ${v} bp`}
                  />
                  <Legend verticalAlign="top" wrapperStyle={{ fontSize: 11, paddingBottom: 8 }} />
                  <Area
                    type="monotone"
                    dataKey="hdna"
                    name="H-DNA"
                    stroke="#6366f1"
                    fill="url(#hdnaGrad)"
                    dot={false}
                    strokeWidth={1.5}
                    baseValue={0}
                  />
                  <Area
                    type="monotone"
                    dataKey="non_hdna"
                    name="Non-H-DNA"
                    stroke="#94a3b8"
                    fill="url(#nonHdnaGrad)"
                    dot={false}
                    strokeWidth={1.5}
                    baseValue={0}
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </>
        )}
      </div>

      {/* Spacer length distribution */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4">
          <h3 className="font-semibold text-gray-700 mb-1 text-sm">Spacer Length Distribution</h3>
          <p className="text-xs text-gray-400 mb-3">Distribution of central spacer lengths in mirror repeats classified as H-DNA</p>
          {spacerBins ? (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={spacerBins} margin={{ top: 4, right: 16, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="spacer_length" tick={{ fontSize: 10 }} label={{ value: 'Spacer length (bp)', position: 'insideBottom', offset: -10, fontSize: 11 }} />
                <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => v >= 1e6 ? `${(v/1e6).toFixed(1)}M` : v >= 1000 ? `${(v/1000).toFixed(0)}k` : v} />
                <Tooltip formatter={(v: unknown) => typeof v === 'number' ? v.toLocaleString() : String(v)} />
                <Bar dataKey="hdna_count" name="H-DNA sites" fill="#f59e0b" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : <div className="h-48 flex items-center justify-center text-gray-300 text-sm">Loading…</div>}
        </div>
      </div>
    </div>
  )
}
