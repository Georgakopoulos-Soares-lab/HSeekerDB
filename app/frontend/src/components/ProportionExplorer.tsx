// src/components/ProportionExplorer.tsx — F3: GA/GT/AT Proportion Explorer
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchProportionBins } from '../api/queries'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts'

type PropKey = 'ga' | 'gt' | 'at'

const PROP_LABELS: Record<PropKey, string> = {
  ga: 'GA Proportion (pyrimidine %)',
  gt: 'GT Proportion',
  at: 'AT Proportion',
}

// ─── Main component ──────────────────────────────────────────────────────────
export default function ProportionExplorer() {
  const [prop, setProp] = useState<PropKey>('ga')

  const { data: bins, isLoading } = useQuery({
    queryKey: ['proportionBins', prop],
    queryFn: () => fetchProportionBins(prop),
  })

  // Pivot bins for histogram
  type Row = { bin_label: number; hdna: number; non_hdna: number }
  const rows: Row[] = []
  if (bins) {
    const map = new Map<number, Row>()
    for (const b of bins) {
      if (!map.has(b.bin_label)) map.set(b.bin_label, { bin_label: b.bin_label, hdna: 0, non_hdna: 0 })
      const row = map.get(b.bin_label)!
      if (b.is_hdna === 1) row.hdna = b.count
      else row.non_hdna = b.count
    }
    rows.push(...Array.from(map.values()).sort((a, b) => a.bin_label - b.bin_label))
  }

  return (
    <div className="space-y-5">
      {/* Proportion selector */}
      <div className="flex gap-2">
        {(Object.keys(PROP_LABELS) as PropKey[]).map((p) => (
          <button
            key={p}
            className={`px-4 py-1.5 rounded-full text-xs font-semibold border transition-all ${
              prop === p
                ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                : 'bg-white text-gray-600 border-gray-300 hover:border-indigo-400 hover:text-indigo-600'
            }`}
            onClick={() => setProp(p)}
          >
            {p.toUpperCase()}
          </button>
        ))}
      </div>

      <div className="bg-blue-50 border border-blue-100 rounded-xl px-4 py-3 text-xs text-blue-700">
        Site counts binned by {prop.toUpperCase()} dinucleotide proportion (0–100%), split by H-DNA classification.
        Higher GA proportions strongly correlate with H-DNA classification.
      </div>

      {isLoading && (
        <div className="flex items-center justify-center py-12">
          <div className="w-7 h-7 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
        </div>
      )}

      {rows.length > 0 && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
          <h3 className="font-semibold text-gray-700 mb-1">{PROP_LABELS[prop]}</h3>
          <p className="text-xs text-gray-400 mb-4">Each bar = sites with {prop.toUpperCase()} proportion in a 5-percentile bin</p>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={rows} margin={{ top: 4, right: 16, left: 0, bottom: 25 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="bin_label"
                tickFormatter={(v) => `${(v * 100).toFixed(0)}%`}
                label={{ value: `${prop.toUpperCase()} proportion (binned)`, position: 'insideBottom', offset: -12, fontSize: 11 }}
                tick={{ fontSize: 10 }}
              />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => v >= 1e6 ? `${(v/1e6).toFixed(1)}M` : v >= 1000 ? `${(v/1000).toFixed(0)}k` : v} />
              <Tooltip
                formatter={(v: unknown) => typeof v === 'number' ? v.toLocaleString() : String(v)}
                labelFormatter={(v: unknown) => {
                  const n = typeof v === 'number' ? v : parseFloat(String(v))
                  return isNaN(n) ? String(v) : `${prop.toUpperCase()} ∈ [${(n * 100).toFixed(0)}%, ${((n + 0.05) * 100).toFixed(0)}%)`
                }}
              />
              <Legend verticalAlign="top" wrapperStyle={{ fontSize: 11, paddingBottom: 8 }} />
              <Bar dataKey="hdna" name="H-DNA" fill="#6366f1" radius={[3, 3, 0, 0]} />
              <Bar dataKey="non_hdna" name="Non-H-DNA" fill="#c7d2fe" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
