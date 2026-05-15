// src/components/AdvancedSearch.tsx — F6: Multi-field Advanced Search
import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { advancedSearch } from '../api/queries'
import type { AdvancedSearchRequest, PaginatedSites } from '../api/types'

const emptyForm = (): AdvancedSearchRequest => ({})

export default function AdvancedSearch() {
  const [form, setForm] = useState<AdvancedSearchRequest>(emptyForm())
  const [result, setResult] = useState<PaginatedSites | null>(null)

  const mutation = useMutation({
    mutationFn: advancedSearch,
    onSuccess: (data) => setResult(data),
  })

  const set = <K extends keyof AdvancedSearchRequest>(k: K, v: AdvancedSearchRequest[K]) =>
    setForm((f) => ({ ...f, [k]: v || undefined }))

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    mutation.mutate({ ...form, limit: 200 })
  }

  return (
    <div className="space-y-5">
      <div className="bg-blue-50 border border-blue-100 rounded-xl px-4 py-3 text-xs text-blue-700">
        Search across 89M mirror-repeat sites using multiple filters. Leave fields blank to match all. Results are capped at 200 rows — use Data Export for complete datasets.
      </div>

      <form onSubmit={handleSubmit} className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 grid grid-cols-2 md:grid-cols-3 gap-4 text-sm">
        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Assembly Accession</label>
          <input
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none font-mono text-xs"
            placeholder="e.g. GCA_000003025.7"
            value={form.assembly_acc ?? ''}
            onChange={(e) => set('assembly_acc', e.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Sequence ID</label>
          <input
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none font-mono text-xs"
            placeholder="e.g. CM000812.6"
            value={form.seq_id ?? ''}
            onChange={(e) => set('seq_id', e.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">H-DNA Status</label>
          <select
            className="border border-gray-200 rounded-lg px-3 py-2 bg-white focus:border-indigo-400 focus:outline-none"
            value={form.is_hdna ?? ''}
            onChange={(e) => set('is_hdna', e.target.value !== '' ? Number(e.target.value) : undefined)}
          >
            <option value="">Any</option>
            <option value="1">H-DNA only</option>
            <option value="0">Non-H-DNA only</option>
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Genomic Start ≥</label>
          <input type="number" min={0}
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none"
            value={form.start ?? ''}
            onChange={(e) => set('start', e.target.value ? Number(e.target.value) : undefined)} />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Genomic End ≤</label>
          <input type="number" min={0}
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none"
            value={form.end ?? ''}
            onChange={(e) => set('end', e.target.value ? Number(e.target.value) : undefined)} />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Min Arm Length (bp)</label>
          <input type="number" min={0}
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none"
            value={form.min_arm_length ?? ''}
            onChange={(e) => set('min_arm_length', e.target.value ? Number(e.target.value) : undefined)} />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Max Arm Length (bp)</label>
          <input type="number" min={0}
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none"
            value={form.max_arm_length ?? ''}
            onChange={(e) => set('max_arm_length', e.target.value ? Number(e.target.value) : undefined)} />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Min GA Proportion</label>
          <input type="number" step="0.01" min="0" max="1"
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none"
            value={form.min_ga_proportion ?? ''}
            onChange={(e) => set('min_ga_proportion', e.target.value ? Number(e.target.value) : undefined)} />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Max GA Proportion</label>
          <input type="number" step="0.01" min="0" max="1"
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none"
            value={form.max_ga_proportion ?? ''}
            onChange={(e) => set('max_ga_proportion', e.target.value ? Number(e.target.value) : undefined)} />
        </div>

        <div className="flex flex-col gap-1 col-span-2">
          <label className="text-xs font-medium text-gray-500 uppercase tracking-wide">Arm Sequence Contains</label>
          <input
            className="border border-gray-200 rounded-lg px-3 py-2 focus:border-indigo-400 focus:outline-none font-mono text-xs"
            placeholder="e.g. GCCC"
            value={form.arm_sequence_contains ?? ''}
            onChange={(e) => set('arm_sequence_contains', e.target.value.toUpperCase())}
          />
        </div>

        <div className="col-span-full flex gap-2 pt-1">
          <button
            type="submit"
            className="bg-indigo-600 text-white px-6 py-2 rounded-lg hover:bg-indigo-700 disabled:opacity-50 font-semibold transition"
            disabled={mutation.isPending}
          >
            {mutation.isPending ? 'Searching…' : 'Search'}
          </button>
          <button
            type="button"
            className="border border-gray-200 px-4 py-2 rounded-lg text-gray-600 hover:bg-gray-50 transition"
            onClick={() => { setForm(emptyForm()); setResult(null) }}
          >
            Clear
          </button>
        </div>
      </form>

      {mutation.isError && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 text-sm flex items-start gap-2">
          <span className="font-semibold">Error:</span>
          <span>{(mutation.error as Error).message}</span>
        </div>
      )}

      {mutation.isPending && (
        <div className="flex items-center gap-3 text-sm text-gray-500 py-4">
          <div className="w-5 h-5 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin flex-shrink-0" />
          Searching 89M sites…
        </div>
      )}

      {result && !mutation.isPending && (
        <div>
          <div className="flex items-center justify-between mb-2">
            <p className="text-xs text-gray-500">
              <span className="font-semibold text-gray-700">{result.returned.toLocaleString()}</span> results
              {result.next_cursor ? <span className="text-amber-600"> · truncated — use Data Export for full results</span> : ''}
            </p>
          </div>
          <div className="overflow-auto max-h-[500px] rounded-xl shadow-sm border border-gray-100">
            <table className="min-w-full text-xs bg-white">
              <thead className="bg-slate-50 text-gray-600 sticky top-0 border-b">
                <tr>
                  {['ID', 'Assembly', 'Sequence ID', 'Start', 'End', 'Arm bp', 'Spacer bp', 'GA %', 'Arm Sequence', 'H-DNA'].map((h) => (
                    <th key={h} className="px-3 py-2 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.items.map((s, i) => (
                  <tr key={s.id} className={`border-t hover:bg-indigo-50/40 ${i % 2 ? 'bg-gray-50/50' : ''}`}>
                    <td className="px-3 py-1.5 text-gray-400 font-mono">{s.id}</td>
                    <td className="px-3 py-1.5 font-mono text-gray-700">{s.assembly_acc}</td>
                    <td className="px-3 py-1.5 font-mono text-gray-700">{s.chromosome_name ?? s.seq_id}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.start.toLocaleString()}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.end.toLocaleString()}</td>
                    <td className="px-3 py-1.5 tabular-nums font-medium">{s.arm_length}</td>
                    <td className="px-3 py-1.5 tabular-nums">{s.spacer_length}</td>
                    <td className="px-3 py-1.5 tabular-nums">{(s.ga_proportion * 100).toFixed(1)}%</td>
                    <td className="px-3 py-1.5 font-mono text-indigo-700 max-w-[200px] truncate">{s.arm_sequence}</td>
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
        </div>
      )}
    </div>
  )
}
