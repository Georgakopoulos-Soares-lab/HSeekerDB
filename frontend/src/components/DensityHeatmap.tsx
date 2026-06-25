// src/components/DensityHeatmap.tsx — Density Heatmap (unavailable for current dataset)
import { Database } from 'lucide-react'

// The current dataset has no precomputed density windows (fetchDensityWindows
// always resolves to []), and there is no chromosomes table. The density
// heatmap cannot be rendered, so we show a friendly empty-state panel.
export default function DensityHeatmap() {
  return (
    <div className="space-y-5">
      <div className="flex flex-col items-center justify-center text-center py-16 text-gray-400 bg-white rounded-xl border border-dashed border-gray-200">
        <Database size={32} className="mb-3 text-gray-300" />
        <p className="font-medium text-gray-500">Density heatmap is not available for the current dataset</p>
        <p className="text-xs mt-1">This dataset does not include precomputed genomic density windows.</p>
      </div>
    </div>
  )
}
