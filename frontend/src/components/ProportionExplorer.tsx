// src/components/ProportionExplorer.tsx — GA%/CT% composition explorer
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchProportionBins } from '../api/queries'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts'

type PropKey = 'ga' | 'ct'

const PROP_LABELS: Record<PropKey, string> = {
  ga: 'GA% (purine content of arm)',
  ct: 'CT% (pyrimidine content of arm)',
}

// ─── Main component ──────────────────────────────────────────────────────────
export default function ProportionExplorer() {
  const [prop, setProp] = useState<PropKey>('ga')

  const { data: bins, isLoading } = useQuery({
    queryKey: ['proportionBins', prop],
    queryFn: () => fetchProportionBins(prop),
  })

  const rows = (bins ?? [])
    .map((b) => ({ bin_label: b.bin_label, count: b.count }))
    .sort((a, b) => a.bin_label - b.bin_label)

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
            {p.toUpperCase()}%
          </button>
        ))}
      </div>

      <div className="bg-blue-50 border border-blue-100 rounded-xl px-4 py-3 text-xs text-blue-700">
        Site counts binned by {prop.toUpperCase()}% (0–100%, 10% bins). Every site is a
        homopurine/homopyrimidine mirror repeat, so high GA% (purine) and high CT% (pyrimidine)
        dominate the distribution.
      </div>

      {isLoading && (
        <div className="flex items-center justify-center py-12">
          <div className="w-7 h-7 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
        </div>
      )}

      {rows.length > 0 && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
          <h3 className="font-semibold text-gray-700 mb-1">{PROP_LABELS[prop]}</h3>
          <p className="text-xs text-gray-400 mb-4">Each bar = sites with {prop.toUpperCase()}% in a 10-percentile bin</p>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={rows} margin={{ top: 4, right: 16, left: 0, bottom: 25 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="bin_label"
                tickFormatter={(v) => `${v}%`}
                label={{ value: `${prop.toUpperCase()}% (binned)`, position: 'insideBottom', offset: -12, fontSize: 11 }}
                tick={{ fontSize: 10 }}
              />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => v >= 1e6 ? `${(v/1e6).toFixed(1)}M` : v >= 1000 ? `${(v/1000).toFixed(0)}k` : v} />
              <Tooltip
                formatter={(v: unknown) => typeof v === 'number' ? v.toLocaleString() : String(v)}
                labelFormatter={(v: unknown) => {
                  const n = typeof v === 'number' ? v : parseFloat(String(v))
                  return isNaN(n) ? String(v) : `${prop.toUpperCase()}% ∈ [${n}%, ${n + 10}%)`
                }}
              />
              <Legend verticalAlign="top" wrapperStyle={{ fontSize: 11, paddingBottom: 8 }} />
              <Bar dataKey="count" name="Sites" fill="#6366f1" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
