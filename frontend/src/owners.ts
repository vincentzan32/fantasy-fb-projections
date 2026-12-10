import { api, type Owners } from './api'
import { useAsync } from './hooks'

// One request per page load, shared by every component that labels players by owner.
let cached: Promise<Owners> | undefined

/** Who rosters whom in the connected league. Errors (no league configured) just mean no
 * owner labels: pages that use this keep working without them. */
export function useOwners() {
  return useAsync(() => {
    cached ??= api.owners().catch((e) => {
      cached = undefined // let a later page retry
      throw e
    })
    return cached
  }, [])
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
