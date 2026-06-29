// src/components/TaxonomyLandscape.tsx
// Drill-down taxonomy treemap for the Visualizations homepage (TFBS-Atlas style).
// Click a tile to zoom into its children (domain → phylum → class → … → genus);
// breadcrumb navigates back. Tiles sized by total or perfect H-DNA sites.
// Data is a single precomputed nested tree (cached server-side) → instant drill.
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Trees, ChevronRight } from 'lucide-react'
import { fetchTaxonomyTree } from '../api/queries'
import type { TaxNode } from '../api/types'

// ── squarified treemap layout (Bruls et al.) — self-rendered for full control ──
interface Tile { name: string; size: number; fill: string; leaf: boolean; node: TaxNode }
interface LaidTile extends Tile { x: number; y: number; w: number; h: number }

function worst(areas: number[], side: number): number {
  const s = areas.reduce((a, b) => a + b, 0)
  const max = Math.max(...areas), min = Math.min(...areas)
  return Math.max((side * side * max) / (s * s), (s * s) / (side * side * min))
}

function squarify(items: Tile[], W: number, H: number): LaidTile[] {
  const nodes = items.filter((i) => i.size > 0)
  if (!nodes.length) return []
  const total = nodes.reduce((s, n) => s + n.size, 0)
  const areas = nodes.map((n) => (n.size / total) * (W * H))
  const out: LaidTile[] = []
  let rx = 0, ry = 0, rw = W, rh = H
  let i = 0
  while (i < nodes.length) {
    const side = Math.min(rw, rh)
    let row = [areas[i]]
    let j = i + 1
    while (j < nodes.length && worst(row, side) >= worst([...row, areas[j]], side)) {
      row.push(areas[j]); j++
    }
    const rowArea = row.reduce((a, b) => a + b, 0)
    const thick = rowArea / side
    if (rw >= rh) {
      let cy = ry
      for (let k = 0; k < row.length; k++) {
        const nh = row[k] / thick
        out.push({ ...nodes[i + k], x: rx, y: cy, w: thick, h: nh })
        cy += nh
      }
      rx += thick; rw -= thick
    } else {
      let cx = rx
      for (let k = 0; k < row.length; k++) {
        const nw = row[k] / thick
        out.push({ ...nodes[i + k], x: cx, y: ry, w: nw, h: thick })
        cx += nw
      }
      ry += thick; rh -= thick
    }
    i = j
  }
  return out
}

type Metric = 'total_sites' | 'perfect_sites' | 'assembly_count'

const DOMAIN_COLORS: Record<string, string> = {
  Bacteria: '#4f46e5', Viruses: '#ef4444', Eukaryota: '#10b981', Archaea: '#f59e0b',
}
const FALLBACK = '#6366f1'

const fmt = (v: number) =>
  v >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : v >= 1e6 ? `${(v / 1e6).toFixed(1)}M`
    : v >= 1e3 ? `${(v / 1e3).toFixed(0)}k` : String(v)

// Shade a base hex toward white by `t` (0..1) so sibling tiles read apart.
function shade(hex: string, t: number): string {
  const n = parseInt(hex.slice(1), 16)
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255
  const m = (c: number) => Math.round(c + (255 - c) * t)
  return `#${((m(r) << 16) | (m(g) << 8) | m(b)).toString(16).padStart(6, '0')}`
}

export default function TaxonomyLandscape() {
  const { data: tree, isLoading } = useQuery({ queryKey: ['taxTree'], queryFn: fetchTaxonomyTree })
  const [path, setPath] = useState<string[]>([])
  const [metric, setMetric] = useState<Metric>('perfect_sites')

  // Walk the tree to the node addressed by `path`.
  const current: TaxNode | null = useMemo(() => {
    if (!tree) return null
    let n: TaxNode = tree
    for (const name of path) {
      const next = (n.children ?? []).find((c) => c.name === name)
      if (!next) break
      n = next
    }
    return n
  }, [tree, path])

  const domain = path[0] ?? null
  const baseColor = domain ? (DOMAIN_COLORS[domain] ?? FALLBACK) : null

  // Children of the current node → treemap tiles for the chosen metric.
  const data: Tile[] = useMemo(() => {
    const kids = current?.children ?? []
    return kids
      .map((c, i): Tile => ({
        name: c.name,
        size: c[metric],
        node: c,
        leaf: !c.children || c.children.length === 0,
        // root level: color per-domain; deeper: shade the domain color by rank order
        fill: baseColor ? shade(baseColor, Math.min(0.55, i * 0.04)) : (DOMAIN_COLORS[c.name] ?? FALLBACK),
      }))
      .filter((d) => d.size > 0)
  }, [current, metric, baseColor])

  const laid = useMemo(() => squarify(data, 1000, 460), [data])

  const descend = (name: string) => {
    const child = (current?.children ?? []).find((c) => c.name === name)
    if (child && child.children && child.children.length) setPath((p) => [...p, name])
  }

  const crumbs = ['Life', ...path]

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4 space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <Trees size={16} className="text-indigo-600" />
        <h3 className="text-sm font-semibold text-gray-700">Taxonomic distribution of H-DNA sites</h3>
        <div className="ml-auto flex items-center gap-0.5 bg-slate-100 rounded-lg p-0.5 text-xs">
          {([['total_sites', 'Total sites'], ['perfect_sites', 'Perfect sites'], ['assembly_count', 'Assemblies']] as const).map(([k, l]) => (
            <button key={k} type="button" onClick={() => setMetric(k)}
              className={`px-2.5 py-1 rounded-md font-medium ${metric === k ? 'bg-white shadow-sm text-indigo-700' : 'text-gray-500'}`}>{l}</button>
          ))}
        </div>
      </div>

      {/* Breadcrumb */}
      <div className="flex items-center gap-1 text-xs flex-wrap">
        {crumbs.map((c, i) => (
          <span key={i} className="flex items-center gap-1">
            {i > 0 && <ChevronRight size={12} className="text-gray-300" />}
            <button type="button" onClick={() => setPath(path.slice(0, i))}
              className={`px-1.5 py-0.5 rounded ${i === crumbs.length - 1 ? 'font-semibold text-indigo-700' : 'text-gray-500 hover:text-indigo-600 hover:underline'}`}>
              {c}
            </button>
          </span>
        ))}
        {current && (
          <span className="ml-2 text-gray-400">
            {fmt(current.total_sites)} sites · {fmt(current.perfect_sites)} perfect · {current.assembly_count.toLocaleString()} assemblies
          </span>
        )}
      </div>

      <p className="text-[11px] text-gray-400">
        Tile size = {metric === 'total_sites' ? 'total H-DNA sites' : metric === 'perfect_sites' ? 'perfect repeats' : 'assemblies'}.
        Click a tile to drill down (domain → phylum → … → genus); use the breadcrumb to go back.
      </p>

      {isLoading ? (
        <div className="h-80 flex items-center justify-center text-gray-300 text-sm">Loading tree…</div>
      ) : data.length === 0 ? (
        <div className="h-80 flex items-center justify-center text-gray-300 text-sm">No data below this taxon for this metric.</div>
      ) : (
        <svg viewBox="0 0 1000 460" width="100%" style={{ height: 460 }} preserveAspectRatio="xMidYMid meet">
          {laid.map((t) => (
            <g key={t.name} onClick={() => !t.leaf && descend(t.name)} style={{ cursor: t.leaf ? 'default' : 'pointer' }}>
              <rect x={t.x} y={t.y} width={t.w} height={t.h} rx={2}
                fill={t.fill} stroke="#fff" strokeWidth={1.5} fillOpacity={0.9}>
                <title>{`${t.node.name} (${t.node.rank})\n${t.node.total_sites.toLocaleString()} sites · ${t.node.perfect_sites.toLocaleString()} perfect\n${t.node.assembly_count.toLocaleString()} assemblies${t.leaf ? '' : '\n▸ click to drill down'}`}</title>
              </rect>
              {t.w > 50 && t.h > 20 && (
                <text x={t.x + 5} y={t.y + 15} fontSize={11} fontWeight={600} fill="#fff" pointerEvents="none">{t.name}</text>
              )}
              {t.w > 50 && t.h > 34 && (
                <text x={t.x + 5} y={t.y + 28} fontSize={9} fill="#ffffffd0" pointerEvents="none">{fmt(t.size)}</text>
              )}
            </g>
          ))}
        </svg>
      )}
    </div>
  )
}
