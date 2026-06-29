// src/components/scoring/useSequenceScoring.tsx
//
// Reusable sequence-annotation scoring for any table of HDNASite rows.
// A table calls `useSequenceScoring(rows)` and gets back:
//   • Panel      — tool selector + expandable parameter panes + Annotate button
//   • headCells  — <th> cells to append to the table header row
//   • rowCells(id) — <td> cells to append to each data row
//   • Viz        — dynamic charts + summary stats from the latest annotation
//   • hasResults — whether an annotation is currently shown
import { useMemo, useState, type ReactNode } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import { ChevronDown, ChevronRight, Sparkles, Loader2, AlertCircle, Info } from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell,
} from 'recharts'
import { fetchScoringTools, annotateSequences } from '../../api/queries'
import type {
  HDNASite, ScoringTool, ScoringParamSpec, ScoringResultField,
} from '../../api/types'

type ParamValue = number | string | boolean | string[]
type ParamMap = Record<string, ParamValue>

const BAR_COLORS = ['#4f46e5', '#0ea5e9', '#f59e0b', '#10b981', '#ef4444', '#8b5cf6', '#ec4899', '#14b8a6']

// ── parameter defaults from a tool's spec ───────────────────────────────────
function defaultsFor(tool: ScoringTool): ParamMap {
  const m: ParamMap = {}
  for (const p of tool.param_specs) m[p.key] = p.default
  return m
}

// ── value formatting for table cells ────────────────────────────────────────
function fmtCell(kind: ScoringResultField['kind'], v: unknown): ReactNode {
  if (v === null || v === undefined || v === '') {
    if (kind === 'bool') return <span className="text-gray-300">—</span>
    return <span className="text-gray-300">—</span>
  }
  if (kind === 'bool') {
    const yes = v === true
    return (
      <span className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold ${
        yes ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-100 text-gray-400'
      }`}>{yes ? 'yes' : 'no'}</span>
    )
  }
  if (kind === 'number') {
    const n = typeof v === 'number' ? v : Number(v)
    if (Number.isNaN(n)) return String(v)
    // keep small p-values readable
    if (n !== 0 && Math.abs(n) < 0.001) return n.toExponential(2)
    return n.toLocaleString(undefined, { maximumFractionDigits: 2 })
  }
  if (kind === 'int') return Number(v).toLocaleString()
  if (kind === 'str') {
    return (
      <span className="font-mono text-[11px] text-gray-600 max-w-[220px] truncate inline-block align-bottom" title={String(v)}>
        {String(v)}
      </span>
    )
  }
  return String(v) // category
}

// ── histogram binning for numeric viz ───────────────────────────────────────
function histogram(values: number[], bins = 12): { label: string; count: number }[] {
  const vals = values.filter((v) => Number.isFinite(v))
  if (vals.length === 0) return []
  const min = Math.min(...vals)
  const max = Math.max(...vals)
  if (min === max) return [{ label: min.toLocaleString(undefined, { maximumFractionDigits: 2 }), count: vals.length }]
  const width = (max - min) / bins
  const out = Array.from({ length: bins }, (_, i) => ({
    label: `${(min + i * width).toFixed(width < 1 ? 2 : 0)}`,
    count: 0,
  }))
  for (const v of vals) {
    let idx = Math.floor((v - min) / width)
    if (idx >= bins) idx = bins - 1
    if (idx < 0) idx = 0
    out[idx].count += 1
  }
  return out
}

function categoryCounts(values: unknown[]): { label: string; count: number }[] {
  const m = new Map<string, number>()
  for (const v of values) {
    const k = v === null || v === undefined || v === '' ? '—' : String(v)
    m.set(k, (m.get(k) ?? 0) + 1)
  }
  return Array.from(m, ([label, count]) => ({ label, count })).sort((a, b) => b.count - a.count)
}

// ── help tooltip (hover the ⓘ icon; also a native title for accessibility) ────
function HelpIcon({ text }: { text?: string }) {
  if (!text) return null
  return (
    <span title={text} className="inline-flex cursor-help text-gray-300 hover:text-indigo-500 align-middle">
      <Info size={12} />
    </span>
  )
}

function FieldLabel({ text, help }: { text: string; help?: string }) {
  return (
    <span className="font-medium inline-flex items-center gap-1" title={help}>
      {text}
      <HelpIcon text={help} />
    </span>
  )
}

// ── parameter input control ─────────────────────────────────────────────────
function ParamInput({
  spec, value, onChange,
}: { spec: ScoringParamSpec; value: ParamValue; onChange: (v: ParamValue) => void }) {
  if (spec.type === 'bool') {
    return (
      <label className="flex items-center gap-2 text-xs text-gray-600" title={spec.help}>
        <input type="checkbox" checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} />
        <FieldLabel text={spec.label} help={spec.help} />
      </label>
    )
  }
  if (spec.type === 'select') {
    return (
      <label className="flex flex-col gap-1 text-xs text-gray-600">
        <FieldLabel text={spec.label} help={spec.help} />
        <select
          className="border border-gray-200 rounded px-2 py-1 bg-white"
          value={String(value)}
          onChange={(e) => onChange(e.target.value)}
        >
          {(spec.options ?? []).map((o) => <option key={o} value={o}>{o}</option>)}
        </select>
      </label>
    )
  }
  if (spec.type === 'multiselect') {
    const selected = Array.isArray(value) ? value : []
    return (
      <div className="flex flex-col gap-1 text-xs text-gray-600">
        <FieldLabel text={spec.label} help={spec.help} />
        <div className="flex flex-wrap gap-1">
          {(spec.options ?? []).map((o) => {
            const on = selected.includes(o)
            return (
              <button
                key={o}
                type="button"
                onClick={() => onChange(on ? selected.filter((x) => x !== o) : [...selected, o])}
                className={`px-2 py-0.5 rounded-full border text-[11px] font-semibold transition ${
                  on ? 'bg-indigo-600 text-white border-indigo-600' : 'bg-white text-gray-500 border-gray-300 hover:border-indigo-400'
                }`}
              >{o}</button>
            )
          })}
        </div>
      </div>
    )
  }
  // number / int
  return (
    <label className="flex flex-col gap-1 text-xs text-gray-600">
      <FieldLabel text={spec.label} help={spec.help} />
      <input
        type="number"
        className="border border-gray-200 rounded px-2 py-1 w-32 bg-white"
        value={value as number}
        min={spec.min}
        max={spec.max}
        step={spec.step ?? (spec.type === 'int' ? 1 : 'any')}
        onChange={(e) => {
          const n = e.target.value === '' ? '' : Number(e.target.value)
          onChange(spec.type === 'int' && n !== '' ? Math.round(n as number) : (n as number))
        }}
      />
    </label>
  )
}

export function useSequenceScoring(rows: HDNASite[]) {
  const { data: tools } = useQuery({ queryKey: ['scoringTools'], queryFn: fetchScoringTools })
  const [selected, setSelected] = useState<string>('')
  const [paramsByTool, setParamsByTool] = useState<Record<string, ParamMap>>({})
  const [expanded, setExpanded] = useState(false)

  // latest annotation result (single active tool shown in table/viz)
  const [activeTool, setActiveTool] = useState<ScoringTool | null>(null)
  const [results, setResults] = useState<Record<string, Record<string, unknown>>>({})

  // pick first available tool once tools load
  const effectiveSelected = useMemo(() => {
    if (selected) return selected
    const first = tools?.find((t) => t.available)
    return first?.name ?? tools?.[0]?.name ?? ''
  }, [selected, tools])

  const selTool = tools?.find((t) => t.name === effectiveSelected) ?? null
  const params: ParamMap = selTool
    ? (paramsByTool[selTool.name] ?? defaultsFor(selTool))
    : {}

  const setParam = (key: string, v: ParamValue) => {
    if (!selTool) return
    setParamsByTool((prev) => ({
      ...prev,
      [selTool.name]: { ...(prev[selTool.name] ?? defaultsFor(selTool)), [key]: v },
    }))
  }

  const mutation = useMutation({
    mutationFn: () => {
      if (!selTool) throw new Error('No tool selected')
      return annotateSequences({
        tool: selTool.name,
        params,
        sequences: rows.map((s) => ({
          id: s.id,
          left_arm: s.left_arm ?? '',
          right_arm: s.right_arm ?? '',
          spacer: s.spacer_sequence,
          arm_length: s.arm_length,
          full_sequence: s.full_sequence,
        })),
      })
    },
    onSuccess: (data) => {
      setResults(data.results)
      setActiveTool(tools?.find((t) => t.name === data.tool) ?? selTool)
    },
  })

  const activeFields = activeTool?.result_fields ?? []
  const hasResults = activeFields.length > 0 && Object.keys(results).length > 0

  // ── header cells ──
  const headCells: ReactNode = hasResults ? (
    <>
      {activeFields.map((f) => (
        <th
          key={`sc-${f.key}`}
          title={f.help}
          className="px-3 py-2 text-left font-semibold whitespace-nowrap bg-indigo-50/70 text-indigo-700"
        >
          <span className="inline-flex items-center gap-1">
            {f.label}
            <HelpIcon text={f.help} />
          </span>
        </th>
      ))}
    </>
  ) : null

  // ── row cells ──
  const rowCells = (id: number): ReactNode => {
    if (!hasResults) return null
    const r = results[String(id)]
    return (
      <>
        {activeFields.map((f) => (
          <td key={`sc-${f.key}-${id}`} className="px-3 py-1.5 tabular-nums bg-indigo-50/30">
            {r ? fmtCell(f.kind, r[f.key]) : <span className="text-gray-300">—</span>}
          </td>
        ))}
      </>
    )
  }

  // ── control panel ──
  const Panel: ReactNode = (
    <div className="bg-white rounded-xl border border-indigo-100 shadow-sm">
      <div className="flex items-center justify-between px-4 py-3 gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <Sparkles size={16} className="text-indigo-600" />
          <span className="text-sm font-semibold text-gray-700">Annotate sequences</span>
          <span className="text-xs text-gray-400">({rows.length} on this page)</span>
        </div>
        <div className="flex items-center gap-1 flex-wrap">
          {(tools ?? []).map((t) => (
            <button
              key={t.name}
              type="button"
              disabled={!t.available}
              title={t.available ? t.description : t.reason}
              onClick={() => setSelected(t.name)}
              className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
                effectiveSelected === t.name
                  ? 'bg-indigo-600 text-white border-indigo-600'
                  : t.available
                    ? 'bg-white text-gray-600 border-gray-300 hover:border-indigo-400'
                    : 'bg-gray-50 text-gray-300 border-gray-200 cursor-not-allowed'
              }`}
            >{t.label}{!t.available && ' (n/a)'}</button>
          ))}
        </div>
      </div>

      {selTool && (
        <div className="border-t border-gray-100">
          <button
            type="button"
            onClick={() => setExpanded((e) => !e)}
            className="w-full flex items-center gap-1 px-4 py-2 text-xs font-medium text-gray-500 hover:text-indigo-600"
          >
            {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            Parameters {selTool.param_specs.length === 0 && '(none — model is parameter-free)'}
          </button>
          {expanded && selTool.param_specs.length > 0 && (
            <div className="px-4 pb-3 flex flex-wrap gap-4">
              {selTool.param_specs.map((spec) => (
                <ParamInput key={spec.key} spec={spec} value={params[spec.key]} onChange={(v) => setParam(spec.key, v)} />
              ))}
            </div>
          )}
        </div>
      )}

      <div className="border-t border-gray-100 px-4 py-3 flex items-center gap-3">
        <button
          type="button"
          disabled={!selTool || !selTool.available || rows.length === 0 || mutation.isPending}
          onClick={() => mutation.mutate()}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {mutation.isPending ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
          {mutation.isPending ? 'Scoring…' : `Score with ${selTool?.label ?? '…'}`}
        </button>
        {mutation.isSuccess && (
          <span className="text-xs text-gray-500">
            Scored {mutation.data.scored}/{mutation.data.requested} sequences with {activeTool?.label}.
          </span>
        )}
        {mutation.isError && (
          <span className="text-xs text-red-600 flex items-center gap-1">
            <AlertCircle size={13} /> {(mutation.error as Error)?.message ?? 'Scoring failed'}
          </span>
        )}
      </div>
    </div>
  )

  // ── visualizations ──
  const Viz: ReactNode = hasResults ? (
    <ScoringViz tool={activeTool!} fields={activeFields} results={results} />
  ) : null

  return { Panel, headCells, rowCells, Viz, hasResults }
}

// ── viz component ────────────────────────────────────────────────────────────
function ScoringViz({
  tool, fields, results,
}: { tool: ScoringTool; fields: ScoringResultField[]; results: Record<string, Record<string, unknown>> }) {
  const rowsArr = Object.values(results)
  const n = rowsArr.length

  const charts = fields
    .filter((f) => f.kind === 'number' || f.kind === 'int' || f.kind === 'bool' || f.kind === 'category')
    .map((f) => {
      const raw = rowsArr.map((r) => r[f.key])
      if (f.kind === 'number' || f.kind === 'int') {
        const nums = raw.map((v) => (v === null || v === undefined ? NaN : Number(v))).filter((x) => Number.isFinite(x))
        const data = histogram(nums, 12)
        const mean = nums.length ? nums.reduce((a, b) => a + b, 0) / nums.length : 0
        const max = nums.length ? Math.max(...nums) : 0
        return { field: f, data, kind: 'num' as const, stat: `n=${nums.length} · mean ${mean.toLocaleString(undefined, { maximumFractionDigits: 2 })} · max ${max.toLocaleString(undefined, { maximumFractionDigits: 2 })}` }
      }
      if (f.kind === 'bool') {
        const yes = raw.filter((v) => v === true).length
        const data = [{ label: 'yes', count: yes }, { label: 'no', count: n - yes }]
        return { field: f, data, kind: 'cat' as const, stat: `${yes}/${n} (${n ? ((yes / n) * 100).toFixed(0) : 0}%) positive` }
      }
      const data = categoryCounts(raw)
      return { field: f, data, kind: 'cat' as const, stat: `${data.length} categories` }
    })
    .filter((c) => c.data.length > 0)

  if (charts.length === 0) return null

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4 space-y-1">
      <h3 className="text-sm font-semibold text-gray-700">{tool.label} — score distribution</h3>
      <p className="text-xs text-gray-400 mb-3">Across {n} annotated sequences on this page.</p>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {charts.map((c) => (
          <div key={c.field.key} className="border border-gray-100 rounded-lg p-3">
            <div className="flex items-baseline justify-between mb-2">
              <span className="text-xs font-semibold text-gray-600">{c.field.label}</span>
              <span className="text-[10px] text-gray-400">{c.stat}</span>
            </div>
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={c.data} margin={{ top: 4, right: 8, left: 0, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 9 }} interval={c.kind === 'num' ? 1 : 0} angle={c.kind === 'cat' ? -20 : 0} textAnchor={c.kind === 'cat' ? 'end' : 'middle'} height={c.kind === 'cat' ? 44 : 24} />
                <YAxis tick={{ fontSize: 9 }} allowDecimals={false} width={32} />
                <Tooltip formatter={(v: unknown) => [typeof v === 'number' ? v.toLocaleString() : String(v), 'Sequences']} />
                <Bar dataKey="count" radius={[2, 2, 0, 0]}>
                  {c.data.map((_, i) => <Cell key={i} fill={c.kind === 'cat' ? BAR_COLORS[i % BAR_COLORS.length] : '#4f46e5'} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        ))}
      </div>
    </div>
  )
}
