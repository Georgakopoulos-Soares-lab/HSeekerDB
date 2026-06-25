// src/components/Combobox.tsx — Reusable searchable combobox
import { useState, useRef, useEffect } from 'react'
import { ChevronDown, X } from 'lucide-react'

export interface ComboboxOption {
  value: string
  label: string
  sublabel?: string
}

interface Props {
  options: ComboboxOption[]
  value: string
  onChange: (value: string) => void
  /** Called on every keystroke — use for server-side filtering (debounce in parent) */
  onInputChange?: (input: string) => void
  placeholder?: string
  className?: string
  disabled?: boolean
  /** When true (with onInputChange), shows "Searching…" instead of "No results". */
  loading?: boolean
}

export default function Combobox({
  options,
  value,
  onChange,
  onInputChange,
  placeholder = 'Search…',
  className = '',
  disabled = false,
  loading = false,
}: Props) {
  const [query, setQuery] = useState('')
  const [isEditing, setIsEditing] = useState(false)
  const [open, setOpen] = useState(false)
  const [hi, setHi] = useState(0)
  const ref = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const selected = options.find((o) => o.value === value)

  // Client-side filter; when onInputChange is provided the parent filters server-side
  const visible = onInputChange
    ? options
    : options.filter(
        (o) =>
          !query ||
          o.label.toLowerCase().includes(query.toLowerCase()) ||
          (o.sublabel?.toLowerCase().includes(query.toLowerCase()) ?? false),
      )

  // Close on outside click
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setIsEditing(false)
        setOpen(false)
        setQuery('')
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const select = (opt: ComboboxOption) => {
    onChange(opt.value)
    setQuery('')
    setIsEditing(false)
    setOpen(false)
  }

  const clear = (e: React.MouseEvent) => {
    e.stopPropagation()
    onChange('')
    setQuery('')
    setIsEditing(true)
    onInputChange?.('')
    inputRef.current?.focus()
    setOpen(true)
  }

  const handleFocus = () => {
    setIsEditing(true)
    setQuery('')
    setOpen(true)
    setHi(0)
  }

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = e.target.value
    setIsEditing(true)
    setQuery(v)
    setHi(0)
    onInputChange?.(v)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHi((h) => Math.min(h + 1, visible.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHi((h) => Math.max(h - 1, 0))
    } else if (e.key === 'Enter' && visible[hi]) {
      e.preventDefault()
      select(visible[hi])
    } else if (e.key === 'Escape') {
      setIsEditing(false)
      setOpen(false)
      setQuery('')
    }
  }

  const displayValue = isEditing ? query : (selected?.label ?? '')
  const isOpen = open && isEditing

  return (
    <div ref={ref} className={`relative ${className}`}>
      <div
        className={[
          'flex items-center border rounded-lg bg-white px-3 py-2 text-sm gap-1 cursor-text',
          isOpen ? 'border-indigo-400 ring-1 ring-indigo-100' : 'border-gray-200 hover:border-gray-300',
          disabled ? 'opacity-50 pointer-events-none' : '',
        ].join(' ')}
        onClick={() => { if (!disabled) inputRef.current?.focus() }}
      >
        <input
          ref={inputRef}
          className="flex-1 outline-none bg-transparent min-w-0 placeholder-gray-400"
          style={{ color: !isEditing && selected ? '#374151' : undefined }}
          placeholder={isEditing ? 'Type to filter…' : placeholder}
          value={displayValue}
          onChange={handleChange}
          onFocus={handleFocus}
          onKeyDown={handleKeyDown}
          disabled={disabled}
        />
        {value ? (
          <button
            type="button"
            onMouseDown={(e) => e.preventDefault()}
            onClick={clear}
            className="flex-shrink-0 text-gray-300 hover:text-gray-600 ml-0.5 p-0.5 rounded"
          >
            <X size={12} />
          </button>
        ) : (
          <ChevronDown size={14} className="flex-shrink-0 text-gray-400" />
        )}
      </div>

      {isOpen && (
        <ul className="absolute z-50 top-full mt-1 w-full bg-white border border-gray-200 rounded-lg shadow-lg max-h-60 overflow-y-auto text-sm">
          {visible.length === 0 ? (
            <li className="px-3 py-2 text-gray-400 italic">
              {loading ? 'Searching…' : query ? 'No results' : 'Start typing to search…'}
            </li>
          ) : (
            visible.map((opt, i) => (
              <li
                key={opt.value !== '' ? opt.value : `__empty__${i}`}
                className={`px-3 py-2 cursor-pointer ${i === hi ? 'bg-indigo-50' : 'hover:bg-gray-50'}`}
                onMouseDown={(e) => { e.preventDefault(); select(opt) }}
                onMouseEnter={() => setHi(i)}
              >
                <div className="font-medium text-gray-800 truncate">{opt.label}</div>
                {opt.sublabel && (
                  <div className="text-xs text-gray-400 truncate">{opt.sublabel}</div>
                )}
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  )
}
