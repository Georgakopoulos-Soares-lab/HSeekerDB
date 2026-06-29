// src/components/MotifPresets.tsx
// Dropdown of curated DNA motifs (functional elements + restriction sites).
// Each motif offers Include / Exclude → onPick(seq, name, negate).
import { useState } from 'react'
import { Sparkles, ChevronDown, Plus, Minus } from 'lucide-react'
import { MOTIF_GROUPS } from '../data/motifs'

export default function MotifPresets({
  onPick, label = 'Motif presets',
}: {
  onPick: (seq: string, name: string, negate: boolean) => void
  label?: string
}) {
  const [open, setOpen] = useState(false)

  const pick = (seq: string, name: string, negate: boolean) => {
    onPick(seq, name, negate)
    setOpen(false)
  }

  return (
    <div className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
      >
        <Sparkles size={13} /> {label} <ChevronDown size={13} />
      </button>

      {open && (
        <>
          {/* click-away backdrop */}
          <div className="fixed inset-0 z-20" onClick={() => setOpen(false)} />
          <div className="absolute left-0 z-30 mt-1 max-h-96 w-80 overflow-auto rounded-xl border border-gray-200 bg-white shadow-lg">
            <div className="sticky top-0 bg-white border-b border-gray-100 px-3 py-2 text-[11px] text-gray-400">
              Pick a motif → <span className="text-indigo-600 font-semibold">+ include</span> or{' '}
              <span className="text-rose-600 font-semibold">− exclude</span>
            </div>
            {MOTIF_GROUPS.map((g) => (
              <div key={g.label} className="py-1">
                <div className="px-3 py-1 text-[11px] font-semibold uppercase tracking-wide text-indigo-500/80 bg-slate-50">
                  {g.label}
                </div>
                {g.motifs.map((m) => (
                  <div key={m.name} className="flex items-center gap-2 px-3 py-1 hover:bg-indigo-50/40 text-xs">
                    <span className="flex-1 min-w-0">
                      <span className="text-gray-700">{m.name}</span>{' '}
                      <span className="font-mono text-indigo-600">{m.seq}</span>
                    </span>
                    <button
                      type="button"
                      title={`Include ${m.name}`}
                      onClick={() => pick(m.seq, m.name, false)}
                      className="shrink-0 rounded-md border border-indigo-200 p-1 text-indigo-600 hover:bg-indigo-100"
                    ><Plus size={12} /></button>
                    <button
                      type="button"
                      title={`Exclude ${m.name}`}
                      onClick={() => pick(m.seq, m.name, true)}
                      className="shrink-0 rounded-md border border-rose-200 p-1 text-rose-600 hover:bg-rose-100"
                    ><Minus size={12} /></button>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
