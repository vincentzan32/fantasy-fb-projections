import type { Owners } from '../api'
import { ownerOf, type OwnerFilter } from '../owners'

/** A small pill: "You" for your players, the manager's name for others, "FA" for free agents.
 * `long` spells it out ("Your team", "Owned by …", "Free agent") where there's room. */
export function OwnerTag({ owners, playerId, long = false }: { owners: Owners | undefined; playerId: string; long?: boolean }) {
  const o = ownerOf(owners, playerId)
  if (!o) return null
  const base = 'inline-flex max-w-44 shrink-0 items-center truncate rounded-full px-2 py-0.5 text-[11px] font-medium leading-4'
  if (!o.teamId) {
    return <span className={base} style={{ background: 'var(--good-soft)', color: 'var(--good)' }}
      title="Free agent: not on any roster in your league" data-testid="owner-tag">{long ? 'Free agent' : 'FA'}</span>
  }
  const manager = o.team?.owner || o.team?.name || 'another team'
  const label = o.mine ? (long ? 'Your team' : 'You') : (long ? `Owned by ${manager}` : manager)
  return (
    <span className={base} data-testid="owner-tag"
      title={o.team ? `${o.team.name}${o.team.owner && o.team.owner !== o.team.name ? ` (${o.team.owner})` : ''}` : undefined}
      style={o.mine
        ? { background: 'var(--accent-soft)', color: 'var(--accent-ink)' }
        : { background: 'var(--surface-2)', color: 'var(--text-secondary)' }}>
      {label}
    </span>
  )
}

/** "Show: all / free agents / my team / one team" picker. Hidden until owners load. */
export function OwnerFilterSelect({ owners, value, onChange }: {
  owners: Owners | undefined; value: OwnerFilter; onChange: (f: OwnerFilter) => void
}) {
  if (!owners) return null
  return (
    <select className="input max-w-48 text-sm font-medium sm:max-w-none" value={value} aria-label="Show players"
      onChange={(e) => onChange(e.target.value as OwnerFilter)}>
      <option value="all">All players</option>
      <option value="available">Free agents</option>
      {owners.my_team_id && <option value="mine">My team</option>}
      <optgroup label="By team">
        {owners.teams.map((t) => (
          <option key={t.team_id} value={`team:${t.team_id}`}>
            {t.name}{t.owner && t.owner !== t.name ? ` (${t.owner})` : ''}
          </option>
        ))}
      </optgroup>
    </select>
  )
}
