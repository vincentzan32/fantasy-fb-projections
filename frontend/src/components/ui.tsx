import { useState, type ReactNode } from 'react'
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

/** Debounced player search combobox. */
export function PlayerSearch({ onSelect, placeholder = 'Search players…', value }: {
  onSelect: (p: PlayerHit) => void
  placeholder?: string
  value?: PlayerHit | null
}) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const dq = useDebounced(q)
  const hits = useAsync(() => (dq.length >= 2 ? api.search(dq) : Promise.resolve([])), [dq])
  return (
    <div className="relative w-full max-w-sm">
      <input className="input w-full" placeholder={value ? `${value.name} (${value.position}, ${value.team ?? 'FA'})` : placeholder}
        value={q} onChange={(e) => { setQ(e.target.value); setOpen(true) }}
        onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)}
        role="combobox" aria-expanded={open} aria-label={placeholder} />
      {open && (hits.data?.length ?? 0) > 0 && (
        <ul className="card absolute z-20 mt-1 max-h-72 w-full overflow-auto py-1 text-sm" role="listbox">
          {hits.data!.map((h) => (
            <li key={h.player_id} role="option" aria-selected={false}>
              <button className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-black/5 dark:hover:bg-white/5"
                onMouseDown={() => { onSelect(h); setQ(''); setOpen(false) }}>
                <PositionBadge pos={h.position} />
                <span>{h.name}</span>
                <span className="muted ml-auto text-xs">{h.team}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
