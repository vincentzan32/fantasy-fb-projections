import { useRef, useState, type ReactNode } from 'react'
import { api, ApiError, type PlayerHit } from '../api'
import { useAsync, useDebounced } from '../hooks'

export function PageTitle({ title, sub }: { title: string; sub?: ReactNode }) {
  return (
    <div className="mb-5">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {sub && <p className="muted mt-1 text-sm">{sub}</p>}
    </div>
  )
}

export function ErrorBox({ error }: { error: Error }) {
  const notConfigured = error instanceof ApiError && error.status === 503
  return (
    <div className="card p-4 text-sm" role="alert">
      <strong>{notConfigured ? 'League not connected' : 'Something went wrong'}</strong>
      <p className="muted mt-1">{error.message}</p>
      {notConfigured && (
        <p className="muted mt-1">Set LEAGUE_ID, ESPN_S2 and ESPN_SWID on the API server (see README).</p>
      )}
    </div>
  )
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <p className="muted text-sm">{label}</p>
}

export function PositionBadge({ pos }: { pos: string | null }) {
  return (
    <span className="muted inline-block w-8 rounded border text-center text-[11px] font-semibold"
      style={{ borderColor: 'var(--border)' }}>
      {pos ?? '–'}
    </span>
  )
}

/**
 * Player search combobox.
 *
 * Selection happens on pointer-down with preventDefault, so the input never loses focus
 * mid-click (the old blur-timer approach could close the list before the click landed).
 * Arrow keys + Enter work too. The chosen player shows as a chip right away.
 */
export function PlayerSearch({ onSelect, onClear, placeholder = 'Search players…', value, week }: {
  onSelect: (p: PlayerHit) => void
  onClear?: () => void
  placeholder?: string
  value?: PlayerHit | null
  week?: number
}) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const dq = useDebounced(q.trim(), 150)
  const hits = useAsync(
    () => (dq.length >= 2 ? api.search(dq, week) : Promise.resolve([] as PlayerHit[])), [dq, week])
  const list = dq.length >= 2 ? hits.data ?? [] : []

  const choose = (h: PlayerHit) => {
    onSelect(h)
    setQ('')
    setOpen(false)
    inputRef.current?.blur()
  }
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setActive((i) => Math.min(i + 1, list.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((i) => Math.max(i - 1, 0)) }
    else if (e.key === 'Enter' && list[active]) { e.preventDefault(); choose(list[active]) }
    else if (e.key === 'Escape') { setOpen(false) }
  }

  return (
    <div className="relative w-full max-w-sm">
      {value && !open && !q ? (
        <div className="input flex w-full items-center gap-2" >
          <PositionBadge pos={value.position} />
          <button className="truncate text-left font-medium" onClick={() => { setOpen(true); setTimeout(() => inputRef.current?.focus()) }}>
            {value.name}
          </button>
          <span className="muted text-xs">{value.team}</span>
          {onClear && (
            <button className="muted ml-auto px-1 text-lg leading-none" aria-label={`Clear ${value.name}`} onClick={onClear}>×</button>
          )}
        </div>
      ) : null}
      <input ref={inputRef} className={`input w-full ${value && !open && !q ? 'sr-only' : ''}`}
        placeholder={value ? `Change ${value.name}…` : placeholder}
        value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); setActive(0) }}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)} onKeyDown={onKeyDown}
        role="combobox" aria-expanded={open} aria-autocomplete="list" aria-label={placeholder} />
      {open && dq.length >= 2 && (
        <ul className="card absolute z-30 mt-1 max-h-72 w-full overflow-auto py-1 text-sm shadow-lg" role="listbox">
          {list.map((h, i) => (
            <li key={h.player_id} role="option" aria-selected={i === active}
              className="flex cursor-pointer items-center gap-2 px-3 py-1.5"
              style={i === active ? { background: 'var(--page)' } : undefined}
              onPointerDown={(e) => { e.preventDefault(); choose(h) }}
              onPointerEnter={() => setActive(i)}>
              <PositionBadge pos={h.position} />
              <span>{h.name}</span>
              <span className="muted ml-auto text-xs">{h.team}</span>
            </li>
          ))}
          {list.length === 0 && (
            <li className="muted px-3 py-1.5">{hits.loading ? 'Searching…' : week ? `No players with a week ${week} game match` : 'No players match'}</li>
          )}
        </ul>
      )}
    </div>
  )
}
