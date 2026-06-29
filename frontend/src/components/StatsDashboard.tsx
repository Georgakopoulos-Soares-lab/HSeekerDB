// src/components/StatsDashboard.tsx — F7: Global Statistics Overview
import { useQuery } from '@tanstack/react-query'
import { AlertCircle, RefreshCw } from 'lucide-react'
import { fetchGlobalStats, fetchArmLengthBins, fetchSpacerLengthBins } from '../api/queries'
import ProportionExplorer from './ProportionExplorer'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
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
  const { data: spacerBins } = useQuery({
    queryKey: ['spacerBins'],
    queryFn: fetchSpacerLengthBins,
  })

  if (statsLoading) return <Spinner />
  if (statsError || !stats) {
    return <ApiUnavailable onRetry={() => { void refetchStats() }} isRetrying={statsFetching} />
  }

  const perfectPct = stats.total_sites > 0 ? (stats.perfect_sites * 100 / stats.total_sites) : 0

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Total Mirror Repeat Sites" value={stats.total_sites.toLocaleString()} accent sub="across all assemblies" />
        <StatCard label="Perfect Repeats" value={stats.perfect_sites.toLocaleString()} accent sub={`${perfectPct.toFixed(3)}% of all sites`} />
        <StatCard label="Assemblies" value={stats.unique_assemblies.toLocaleString()} sub="unique NCBI accessions" />
        <StatCard label="Sequences" value={stats.unique_chromosomes.toLocaleString()} sub="unique chromosome/scaffold IDs" />
        <StatCard label="Arm Length (mean)" value={`${stats.arm_length_mean.toFixed(1)} bp`} sub={`median ${stats.arm_length_median.toFixed(0)} bp, max ${stats.arm_length_max.toLocaleString()} bp`} />
        <StatCard label="Arm Length (min)" value={`${stats.arm_length_min} bp`} />
        <StatCard label="Spacer Length (mean)" value={`${stats.spacer_length_mean.toFixed(2)} bp`} />
        <StatCard label="Mirror Identity (mean)" value={`${stats.mirror_identity_mean.toFixed(2)}%`} sub={`mean total length ${stats.total_length_mean.toFixed(0)} bp`} />
      </div>

      {/* Arm length distribution — full width */}
      <div className="bg-white rounded-xl shadow-sm p-4">
        <h3 className="font-semibold text-gray-700 text-sm mb-1">Arm Length Distribution</h3>
        <p className="text-xs text-gray-400 mb-3">
          Site counts by arm length (10 bp bins).
        </p>
        {armBins ? (
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={armBins} margin={{ top: 4, right: 16, left: 0, bottom: 24 }} barCategoryGap="20%">
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="arm_length"
                type="number"
                scale="log"
                domain={['auto', 'auto']}
                tick={{ fontSize: 10 }}
                label={{ value: 'Arm length (bp)', position: 'insideBottom', offset: -12, fontSize: 11 }}
              />
              <YAxis
                scale="log"
                domain={[1, 'auto']}
                tick={{ fontSize: 10 }}
                width={52}
                tickFormatter={(v) => v >= 1e6 ? `${(v/1e6).toFixed(1)}M` : v >= 1000 ? `${(v/1000).toFixed(0)}k` : String(v)}
              />
              <Tooltip
                formatter={(v: unknown, name: unknown) => [typeof v === 'number' ? v.toLocaleString() : String(v), String(name ?? '')]}
                labelFormatter={(label) => `Arm length: ${label}–${Number(label) + 9} bp`}
              />
              <Legend verticalAlign="top" wrapperStyle={{ fontSize: 11, paddingBottom: 8 }} />
              <Bar dataKey="total" name="Sites" fill="#4f46e5" radius={[2, 2, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        ) : <div className="h-48 flex items-center justify-center text-gray-300 text-sm">Loading&hellip;</div>}
      </div>

      {/* Proportion Explorer */}
      <ProportionExplorer />

      {/* Spacer length distribution */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4">
          <div className="flex items-center justify-between mb-1">
            <h3 className="font-semibold text-gray-700 text-sm">Spacer Length Distribution</h3>
          </div>
          <p className="text-xs text-gray-400 mb-3">Site counts by spacer length (bp).</p>
          {spacerBins ? (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={spacerBins} margin={{ top: 4, right: 16, left: 0, bottom: 20 }} barCategoryGap="20%">
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="spacer_length" tick={{ fontSize: 10 }} label={{ value: 'Spacer length (bp)', position: 'insideBottom', offset: -10, fontSize: 11 }} />
                <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => v >= 1e6 ? `${(v/1e6).toFixed(1)}M` : v >= 1000 ? `${(v/1000).toFixed(0)}k` : v} />
                <Tooltip formatter={(v: unknown, name: unknown) => [typeof v === 'number' ? v.toLocaleString() : String(v), String(name ?? '')]} />
                <Legend verticalAlign="top" wrapperStyle={{ fontSize: 11, paddingBottom: 8 }} />
                <Bar dataKey="total" name="Sites" fill="#f59e0b" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : <div className="h-48 flex items-center justify-center text-gray-300 text-sm">Loading…</div>}
        </div>
      </div>
    </div>
  )
}
