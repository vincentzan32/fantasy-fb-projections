import type { Owners } from './api'
import { useLeague } from './league'

/** Who rosters whom in the active league (loaded once by LeagueProvider; my_team_id is the
 * team you picked). Errors (no league configured) just mean no owner labels: pages that
 * use this keep working without them. */
export function useOwners() {
  const lg = useLeague()
  return { data: lg.owners, error: lg.ownersError, loading: lg.ownersLoading }
}

export type OwnerFilter = 'all' | 'available' | 'mine' | `team:${string}`

export function ownerOf(owners: Owners | undefined, playerId: string) {
  if (!owners) return undefined
  const teamId = owners.owners[playerId]
  const team = teamId ? owners.teams.find((t) => t.team_id === teamId) : undefined
  return { teamId, team, mine: teamId != null && teamId === owners.my_team_id }
}

export function matchesOwner(owners: Owners | undefined, playerId: string, f: OwnerFilter) {
  if (f === 'all' || !owners) return true
  const teamId = owners.owners[playerId]
  if (f === 'available') return teamId == null
  if (f === 'mine') return teamId != null && teamId === owners.my_team_id
  return teamId === f.slice('team:'.length)
}
