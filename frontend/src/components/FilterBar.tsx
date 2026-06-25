// src/components/FilterBar.tsx
// Type-driven, extensible filter bar for the Assembly Profile → Sequences sub-tab.
// Each filter is declared in a schema array; adding a new filter requires one config entry.
import { useMemo } from 'react'
import { X } from 'lucide-react'
import type { ComboboxOption } from './Combobox'
import Combobox from './Combobox'

// ── Filter type definitions ───────────────────────────────────────────────────

export type FilterValue = string

export interface FilterState {
  [paramKey: string]: FilterValue
}

interface BaseFilter {
  /** Unique id for this filter */
  id: string
  /** Display label */
  label: string
  /** Icon name from lucide-react (optional) */
  icon?: React.ReactNode
}

export interface TextFilter extends BaseFilter {
  type: 'text'
  placeholder?: string
}

export interface NumberFilter extends BaseFilter {
  type: 'number'
  placeholder?: string
  min?: number
  max?: number
  step?: number
}

export interface RangeFilter extends BaseFilter {
  type: 'range'
  /** The state key for the min value (e.g. 'min_arm') */
  minKey: string
  /** The state key for the max value (e.g. 'max_arm') */
  maxKey: string
  placeholder?: string
  min?: number
  max?: number
  step?: number
}

export interface SelectFilter extends BaseFilter {
  type: 'select'
  options: { value: string; label: string }[]
}

export interface ComboboxFilter extends BaseFilter {
  type: 'combobox'
  placeholder?: string
  getOptions: () => ComboboxOption[]
}

export type FilterConfig = TextFilter | NumberFilter | RangeFilter | SelectFilter | ComboboxFilter

// ── Props ─────────────────────────────────────────────────────────────────────

interface FilterBarProps {
  /** The declarative filter schema */
  schema: FilterConfig[]
  /** Current filter values (Record<paramKey, value>) */
  filters: FilterState
  /** Called when any filter changes */
  onFilterChange: (key: string, value: string) => void
  /** Called to clear all filters */
  onClearAll: () => void
}

// ── Individual filter controls ────────────────────────────────────────────────

function TextFilterControl({ config, value, onChange }: { config: TextFilter; value: string; onChange: (v: string) => void }) {
  return (
    <input
      type="text"
      placeholder={config.placeholder ?? config.label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-44 focus:border-indigo-400 focus:outline-none focus:ring-1 focus:ring-indigo-200"
    />
  )
}

function NumberFilterControl({ config, value, onChange }: { config: NumberFilter; value: string; onChange: (v: string) => void }) {
  return (
    <input
      type="number"
      min={config.min}
      max={config.max}
      step={config.step ?? 1}
      placeholder={config.placeholder ?? config.label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-28 focus:border-indigo-400 focus:outline-none focus:ring-1 focus:ring-indigo-200"
    />
  )
}

function RangeFilterControl({ config, filters, onChange }: { config: RangeFilter; filters: FilterState; onChange: (k: string, v: string) => void }) {
  return (
    <div className="flex items-center gap-1.5">
      <input
        type="number"
        min={config.min}
        max={config.max}
        step={config.step ?? 1}
        placeholder="Min"
        value={filters[config.minKey] ?? ''}
        onChange={(e) => onChange(config.minKey, e.target.value)}
        className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-24 focus:border-indigo-400 focus:outline-none focus:ring-1 focus:ring-indigo-200"
      />
      <span className="text-gray-400 text-xs">–</span>
      <input
        type="number"
        min={config.min}
        max={config.max}
        step={config.step ?? 1}
        placeholder="Max"
        value={filters[config.maxKey] ?? ''}
        onChange={(e) => onChange(config.maxKey, e.target.value)}
        className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-24 focus:border-indigo-400 focus:outline-none focus:ring-1 focus:ring-indigo-200"
      />
    </div>
  )
}

function SelectFilterControl({ config, value, onChange }: { config: SelectFilter; value: string; onChange: (v: string) => void }) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="border border-gray-200 rounded-lg px-3 py-2 text-sm bg-white focus:border-indigo-400 focus:outline-none focus:ring-1 focus:ring-indigo-200"
    >
      {config.options.map((opt) => (
        <option key={opt.value} value={opt.value}>{opt.label}</option>
      ))}
    </select>
  )
}

function ComboboxFilterControl({ config, value, onChange }: { config: ComboboxFilter; value: string; onChange: (v: string) => void }) {
  const options = useMemo(() => config.getOptions(), [config])
  return (
    <Combobox
      className="w-52"
      placeholder={config.placeholder ?? 'Search…'}
      value={value}
      onChange={onChange}
      options={options}
    />
  )
}

// ── Main component ────────────────────────────────────────────────────────────

interface ActiveChip {
  id: string
  label: string
  onClear: () => void
}

function buildActiveChips(
  schema: FilterConfig[],
  filters: FilterState,
  onFilterChange: (key: string, value: string) => void,
): ActiveChip[] {
  const chips: ActiveChip[] = []
  for (const cfg of schema) {
    if (cfg.type === 'range') {
      const lo = filters[cfg.minKey]
      const hi = filters[cfg.maxKey]
      if ((lo && lo !== '') || (hi && hi !== '')) {
        chips.push({
          id: cfg.id,
          label: `${cfg.label}: ${lo || '–'} – ${hi || '–'}`,
          onClear: () => { onFilterChange(cfg.minKey, ''); onFilterChange(cfg.maxKey, '') },
        })
      }
      continue
    }
    const v = filters[cfg.id]
    if (!v || v === '') continue
    let display = v
    if (cfg.type === 'select') display = cfg.options.find((o) => o.value === v)?.label ?? v
    if (cfg.type === 'combobox') display = cfg.getOptions().find((o) => o.value === v)?.label ?? v
    chips.push({ id: cfg.id, label: `${cfg.label}: ${display}`, onClear: () => onFilterChange(cfg.id, '') })
  }
  return chips
}

export default function FilterBar({ schema, filters, onFilterChange, onClearAll }: FilterBarProps) {
  const activeChips = buildActiveChips(schema, filters, onFilterChange)
  const hasActiveFilters = activeChips.length > 0

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4 space-y-3">
      <div className="flex flex-wrap items-start gap-3">
        {schema.map((cfg) => (
          <div key={cfg.id} className="flex flex-col gap-1 min-w-0">
            <label className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 flex items-center gap-1">
              {cfg.icon && <span className="text-gray-300">{cfg.icon}</span>}
              {cfg.label}
            </label>
            {cfg.type === 'text' && (
              <TextFilterControl config={cfg} value={filters[cfg.id] ?? ''} onChange={(v) => onFilterChange(cfg.id, v)} />
            )}
            {cfg.type === 'number' && (
              <NumberFilterControl config={cfg} value={filters[cfg.id] ?? ''} onChange={(v) => onFilterChange(cfg.id, v)} />
            )}
            {cfg.type === 'range' && (
              <RangeFilterControl config={cfg} filters={filters} onChange={onFilterChange} />
            )}
            {cfg.type === 'select' && (
              <SelectFilterControl config={cfg} value={filters[cfg.id] ?? ''} onChange={(v) => onFilterChange(cfg.id, v)} />
            )}
            {cfg.type === 'combobox' && (
              <ComboboxFilterControl config={cfg} value={filters[cfg.id] ?? ''} onChange={(v) => onFilterChange(cfg.id, v)} />
            )}
          </div>
        ))}

      </div>

      {hasActiveFilters && (
        <div className="flex flex-wrap items-center gap-2 border-t border-gray-100 pt-3">
          <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">
            {activeChips.length} active
          </span>
          {activeChips.map((chip) => (
            <span key={chip.id} className="inline-flex items-center gap-1 rounded-full bg-indigo-50 border border-indigo-100 px-2.5 py-1 text-xs text-indigo-700">
              <span>{chip.label}</span>
              <button type="button" onClick={chip.onClear} className="text-indigo-400 hover:text-indigo-700">
                <X size={11} />
              </button>
            </span>
          ))}
          <button
            onClick={onClearAll}
            className="ml-auto px-3 py-1.5 rounded-lg border border-gray-200 text-xs text-gray-500 hover:bg-gray-50 hover:text-gray-700 transition-colors flex items-center gap-1"
          >
            <X size={12} />
            Clear all
          </button>
        </div>
      )}
    </div>
  )
}
