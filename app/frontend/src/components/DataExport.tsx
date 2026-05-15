// src/components/DataExport.tsx — F8: Export to TSV / BED / BED6 / FASTA
import { useState } from 'react'
import axios from 'axios'
import type { AdvancedSearchRequest } from '../api/types'

type Format = 'tsv' | 'bed' | 'bed6' | 'fasta'

const FORMAT_INFO: Record<Format, { label: string; ext: string; mime: string; desc: string }> = {
  tsv: { label: 'TSV', ext: 'tsv', mime: 'text/tab-separated-values', desc: 'Full table with all fields — import into Excel, R, or Python' },
  bed: { label: 'BED3', ext: 'bed', mime: 'text/plain', desc: 'chr, start, end — compatible with IGV, UCSC Genome Browser, BEDTools' },
  bed6: { label: 'BED6', ext: 'bed', mime: 'text/plain', desc: 'BED3 + name, score (arm length), strand — for track visualization' },
  fasta: { label: 'FASTA', ext: 'fa', mime: 'text/plain', desc: 'Arm sequences as FASTA records — for MEME, BLAST, motif analysis' },
}

export default function DataExport() {
  const [fmt, setFmt] = useState<Format>('tsv')
  const [assembly, setAssembly] = useState('')
  const [isHdna, setIsHdna] = useState('')
  const [minArm, setMinArm] = useState('')
  const [maxArm, setMaxArm] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleExport = async () => {
    setError('')
    setLoading(true)
    const body: AdvancedSearchRequest = {
      assembly_acc: assembly || undefined,
      is_hdna: isHdna !== '' ? Number(isHdna) : undefined,
      min_arm_length: minArm !== '' ? Number(minArm) : undefined,
      max_arm_length: maxArm !== '' ? Number(maxArm) : undefined,
    }
    try {
      const resp = await axios.post(`/api/v1/search/export?fmt=${fmt}`, body, {
        responseType: 'blob',
        timeout: 0,
      })
      const url = URL.createObjectURL(new Blob([resp.data]))
      const a = document.createElement('a')
      a.href = url
      a.download = `hdna_export.${FORMAT_INFO[fmt].ext}`
      a.click()
      URL.revokeObjectURL(url)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Export failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="bg-amber-50 border border-amber-100 rounded-xl px-4 py-3 text-xs text-amber-800">
        Exports stream directly to your browser. Large unfiltered exports (all 89M sites) may take several minutes. Use filters to reduce size.
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5 items-start">
        {/* Format selector */}
        <div className="space-y-2">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Export Format</p>
          <div className="space-y-2">
            {(Object.keys(FORMAT_INFO) as Format[]).map((f) => (
              <button
                key={f}
                className={`w-full text-left px-4 py-3 rounded-xl border transition ${
                  fmt === f
                    ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                    : 'bg-white text-gray-700 border-gray-200 hover:border-indigo-300'
                }`}
                onClick={() => setFmt(f)}
              >
                <div className="font-semibold text-sm">{FORMAT_INFO[f].label}</div>
                <div className={`text-xs mt-0.5 ${fmt === f ? 'text-indigo-200' : 'text-gray-400'}`}>{FORMAT_INFO[f].desc}</div>
              </button>
            ))}
          </div>
        </div>

        {/* Filters + download */}
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4 text-sm">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Filters (optional)</p>

          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500">Assembly Accession</label>
            <input
              className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none font-mono"
              placeholder="e.g. GCA_000003025.7"
              value={assembly}
              onChange={(e) => setAssembly(e.target.value)}
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500">H-DNA Status</label>
            <select
              className="border border-gray-200 rounded-lg px-3 py-2 text-sm bg-white focus:border-indigo-400 focus:outline-none"
              value={isHdna}
              onChange={(e) => setIsHdna(e.target.value)}
            >
              <option value="">All sites</option>
              <option value="1">H-DNA only</option>
              <option value="0">Non-H-DNA only</option>
            </select>
          </div>

          <div className="flex gap-3">
            <div className="flex flex-col gap-1 flex-1">
              <label className="text-xs text-gray-500">Min Arm (bp)</label>
              <input type="number" min={0}
                className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none"
                value={minArm} onChange={(e) => setMinArm(e.target.value)} />
            </div>
            <div className="flex flex-col gap-1 flex-1">
              <label className="text-xs text-gray-500">Max Arm (bp)</label>
              <input type="number" min={0}
                className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:border-indigo-400 focus:outline-none"
                value={maxArm} onChange={(e) => setMaxArm(e.target.value)} />
            </div>
          </div>

          {error && (
            <div className="text-red-600 text-xs bg-red-50 border border-red-100 p-3 rounded-lg">{error}</div>
          )}

          <button
            className="w-full bg-indigo-600 text-white py-2.5 rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed font-semibold transition flex items-center justify-center gap-2"
            onClick={handleExport}
            disabled={loading}
          >
            {loading ? (
              <>
                <div className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                Exporting…
              </>
            ) : (
              `Download ${FORMAT_INFO[fmt].label}`
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
