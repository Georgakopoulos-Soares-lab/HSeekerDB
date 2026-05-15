// src/components/SequenceAnalyzer.tsx — F4: Motif Frequency + Sequence Search + Logo
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchMotifFrequency, searchMotif, fetchMotifLogo } from '../api/queries'
import type { PWMPosition } from '../api/types'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts'

// ─── Sequence Logo SVG renderer ──────────────────────────────────────────────
const BASE_COLORS: Record<string, string> = {
  A: '#22c55e',  // green
  C: '#3b82f6',  // blue
  G: '#f59e0b',  // amber
  T: '#ef4444',  // red
}

const COL_W = 26
const BITS_PER_PX = 32   // 2 bits max = 64px column height
const AXIS_H = 18        // bottom axis label area

function SequenceLogo({ pwm }: { pwm: PWMPosition[] }) {
  if (!pwm.length) return null
  const svgH = 2 * BITS_PER_PX + AXIS_H + 8
  const svgW = pwm.length * COL_W + 28

  return (
    <div className="overflow-x-auto">
      <svg width={svgW} height={svgH} className="block">
        {/* Y-axis bit labels */}
        {[0, 1, 2].map((b) => (
          <text
            key={b}
            x={22}
            y={svgH - AXIS_H - b * BITS_PER_PX + 4}
            textAnchor="end"
            fontSize={8}
            fill="#94a3b8"
          >
            {b}
          </text>
        ))}
        <line x1={24} y1={8} x2={24} y2={svgH - AXIS_H} stroke="#e2e8f0" strokeWidth={1} />

        {pwm.map((pos) => {
          const totalH = pos.bits * BITS_PER_PX
          const bases = (['A', 'C', 'G', 'T'] as const).map((b) => ({
            base: b,
            freq: pos[b.toLowerCase() as 'a' | 'c' | 'g' | 't'],
          }))
          // Sort ascending (smallest on top visually = drawn last = on top)
          bases.sort((a, b) => a.freq - b.freq)

          let y = svgH - AXIS_H
          const x = 26 + pos.pos * COL_W

          return (
            <g key={pos.pos}>
              {/* Column background */}
              <rect
                x={x}
                y={svgH - AXIS_H - 2 * BITS_PER_PX}
                width={COL_W - 2}
                height={2 * BITS_PER_PX}
                fill={pos.pos % 2 === 0 ? '#f8fafc' : '#ffffff'}
              />
              {/* Letters stacked from bottom */}
              {bases.map(({ base, freq }) => {
                const h = freq * totalH
                if (h < 0.5) return null
                y -= h
                return (
                  <g key={base} transform={`translate(${x}, ${y})`}>
                    <rect width={COL_W - 2} height={h} fill={BASE_COLORS[base]} rx={1} />
                    {h > 6 && (
                      <text
                        x={(COL_W - 2) / 2}
                        y={h * 0.72}
                        textAnchor="middle"
                        fontSize={Math.min(h * 0.85, COL_W - 4)}
                        fontWeight="bold"
                        fill="white"
                        style={{ userSelect: 'none' }}
                      >
                        {base}
                      </text>
                    )}
                  </g>
                )
              })}
              {/* Position label */}
              <text
                x={x + (COL_W - 2) / 2}
                y={svgH - 2}
                textAnchor="middle"
                fontSize={8}
                fill="#94a3b8"
              >
                {pos.pos + 1}
              </text>
            </g>
          )
        })}

        {/* Y-axis label */}
        <text
          transform={`rotate(-90,10,${(svgH - AXIS_H) / 2})`}
          x={0}
          y={(svgH - AXIS_H) / 2}
          textAnchor="middle"
          fontSize={8}
          fill="#94a3b8"
        >
          bits
        </text>
      </svg>
    </div>
  )
}

// ─── Main component ──────────────────────────────────────────────────────────
export default function SequenceAnalyzer() {
  const [topN, setTopN] = useState(20)
  const [pattern, setPattern] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [cursor, setCursor] = useState<number | undefined>()
  const [logoLength, setLogoLength] = useState(6)
  const [hdnaOnly, setHdnaOnly] = useState(true)
  const [showLogo, setShowLogo] = useState(false)

  const { data: motifs, isLoading: motifsLoading } = useQuery({
    queryKey: ['motifFrequency', topN],
    queryFn: () => fetchMotifFrequency(topN),
  })

  const { data: searchResults, isLoading: searchLoading } = useQuery({
    queryKey: ['motifSearch', pattern, cursor],
    queryFn: () => searchMotif(pattern, cursor),
    enabled: pattern.length >= 3,
  })

  const { data: pwm, isLoading: pwmLoading } = useQuery({
    queryKey: ['motifLogo', logoLength, hdnaOnly],
    queryFn: () => fetchMotifLogo(logoLength, hdnaOnly),
    enabled: showLogo,
    staleTime: 5 * 60 * 1000,
  })

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    setCursor(undefined)
    setPattern(searchInput)
  }

  return (
    <div className="space-y-6">
      {/* Top N motifs */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
        <div className="flex items-center justify-between mb-1">
          <h3 className="font-semibold text-gray-700">Top Arm Sequence Motifs by H-DNA Fraction</h3>
          <select
            className="border border-gray-200 rounded-lg px-2 py-1 text-sm bg-white text-gray-600 focus:border-indigo-400 focus:outline-none"
            value={topN}
            onChange={(e) => setTopN(Number(e.target.value))}
          >
            {[10, 20, 50].map((n) => <option key={n} value={n}>Top {n}</option>)}
          </select>
        </div>
        <p className="text-xs text-gray-400 mb-4">Mirror-repeat arm sequences ranked by fraction of sites classified as H-DNA</p>
        {motifsLoading && (
          <div className="flex items-center justify-center py-10">
            <div className="w-6 h-6 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
          </div>
        )}
        {motifs && (
          <ResponsiveContainer width="100%" height={Math.max(220, topN * 18)}>
            <BarChart data={motifs} layout="vertical" margin={{ top: 4, right: 50, left: 90, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" domain={[0, 1]} tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} tick={{ fontSize: 10 }} />
              <YAxis type="category" dataKey="arm_sequence" tick={{ fontSize: 9, fontFamily: 'monospace' }} width={85} />
              <Tooltip formatter={(v: unknown) => typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : String(v)} />
              <Bar dataKey="hdna_fraction" name="H-DNA fraction" fill="#6366f1" radius={[0, 3, 3, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* ── Sequence Logo ─────────────────────────────────────────────────── */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4">
        <div className="flex items-start justify-between">
          <div>
            <h3 className="font-semibold text-gray-700">Sequence Logo (PWM Viewer)</h3>
            <p className="text-xs text-gray-400 mt-0.5">
              Position weight matrix for arm sequences of a given length. Letter height = information content (bits).
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3 items-center">
          <div className="flex items-center gap-2">
            <label className="text-xs text-gray-500 whitespace-nowrap">Arm length:</label>
            <select
              className="border border-gray-200 rounded-lg px-2 py-1 text-sm bg-white text-gray-600 focus:border-indigo-400 focus:outline-none"
              value={logoLength}
              onChange={(e) => { setLogoLength(Number(e.target.value)); setShowLogo(false) }}
            >
              {[3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30].map((n) => (
                <option key={n} value={n}>{n} bp</option>
              ))}
            </select>
          </div>
          <label className="flex items-center gap-2 text-xs text-gray-500 cursor-pointer">
            <input
              type="checkbox"
              checked={hdnaOnly}
              onChange={(e) => { setHdnaOnly(e.target.checked); setShowLogo(false) }}
              className="rounded text-indigo-600"
            />
            H-DNA only
          </label>
          <button
            onClick={() => setShowLogo(true)}
            className="bg-indigo-600 text-white px-4 py-1.5 rounded-lg text-xs font-medium hover:bg-indigo-700 transition"
          >
            Generate Logo
          </button>
        </div>

        {showLogo && pwmLoading && (
          <div className="flex items-center gap-2 text-sm text-gray-500">
            <div className="w-5 h-5 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin" />
            Computing position weight matrix…
          </div>
        )}

        {showLogo && pwm && pwm.length > 0 && (
          <div className="space-y-2">
            <div className="flex gap-4 text-xs text-gray-500">
              {(['A', 'C', 'G', 'T'] as const).map((b) => (
                <span key={b} className="flex items-center gap-1">
                  <span className="inline-block w-3 h-3 rounded" style={{ backgroundColor: BASE_COLORS[b] }} />
                  {b}
                </span>
              ))}
              <span className="ml-2 text-gray-400">Height = IC (bits), max 2.0</span>
            </div>
            <SequenceLogo pwm={pwm} />
            <p className="text-xs text-gray-400">
              Based on {hdnaOnly ? 'H-DNA classified' : 'all'} arm sequences of length {logoLength} bp (up to 10,000 sampled).
              Y-axis shows information content in bits.
            </p>
          </div>
        )}

        {showLogo && pwm && pwm.length === 0 && (
          <p className="text-xs text-amber-600 bg-amber-50 rounded-lg px-3 py-2">
            No sequences of length {logoLength} bp found. Try a different arm length.
          </p>
        )}
      </div>

      {/* Sequence search */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4">
        <div>
          <h3 className="font-semibold text-gray-700">Search by Arm Sequence Substring</h3>
          <p className="text-xs text-gray-400 mt-0.5">Find all mirror-repeat sites whose arm sequence contains a given motif</p>
        </div>
        <form className="flex gap-2" onSubmit={handleSearch}>
          <input
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm flex-1 font-mono focus:border-indigo-400 focus:outline-none"
            placeholder="e.g. GAAGAA (min 3 chars)"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
          />
          <button
            type="submit"
            className="bg-indigo-600 text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
            disabled={searchInput.length < 3}
          >
            Search
          </button>
        </form>

        {searchLoading && (
          <div className="flex items-center gap-2 text-sm text-gray-500 py-2">
            <div className="w-4 h-4 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin flex-shrink-0" />
            Searching sequences…
          </div>
        )}
        {!pattern && !searchResults && (
          <p className="text-xs text-gray-400 italic">Enter a sequence motif above to search across all 89M sites.</p>
        )}
        {searchResults && !searchLoading && (
          <div>
            <p className="text-xs text-gray-500 mb-2">
              <span className="font-semibold text-gray-700">{searchResults.returned.toLocaleString()}</span> results for <code className="font-mono bg-gray-100 px-1 rounded">{pattern}</code>
            </p>
            <div className="overflow-auto max-h-72 rounded-xl border border-gray-100 shadow-sm">
              <table className="min-w-full text-xs">
                <thead className="bg-slate-50 sticky top-0 border-b">
                  <tr>
                    {['ID', 'Assembly', 'Seq / Chr', 'Start', 'End', 'Arm Sequence', 'H-DNA'].map((h) => (
                      <th key={h} className="px-3 py-2 text-left text-gray-500 font-semibold whitespace-nowrap">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {searchResults.items.map((s) => (
                    <tr key={s.id} className="border-t hover:bg-indigo-50/40">
                      <td className="px-3 py-1.5 text-gray-400 font-mono">{s.id}</td>
                      <td className="px-3 py-1.5 font-mono text-gray-700">{s.assembly_acc}</td>
                      <td className="px-3 py-1.5 font-mono text-gray-700">{s.chromosome_name ?? s.seq_id}</td>
                      <td className="px-3 py-1.5 tabular-nums">{s.start.toLocaleString()}</td>
                      <td className="px-3 py-1.5 tabular-nums">{s.end.toLocaleString()}</td>
                      <td className="px-3 py-1.5 font-mono text-indigo-700">{s.arm_sequence}</td>
                      <td className="px-3 py-1.5">
                        <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${s.is_hdna ? 'bg-red-100 text-red-700' : 'bg-gray-100 text-gray-500'}`}>
                          {s.is_hdna ? 'H-DNA' : 'Non'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {searchResults.next_cursor && (
              <button
                className="mt-2 text-sm text-indigo-500 hover:underline"
                onClick={() => setCursor(searchResults.next_cursor!)}
              >
                Load more →
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
