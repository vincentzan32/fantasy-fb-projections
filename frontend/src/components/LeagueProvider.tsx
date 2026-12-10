import { useMemo, useState, type ReactNode } from 'react'
import { api, setActiveLeague } from '../api'
import { useAsync } from '../hooks'
import { LeagueContext, storage, type LeagueState, type SavedLeague } from '../league'

const SITE_TEAM = 'ffproj.siteTeam' // "my team" in the site's own league, if picked here

/** Holds the active league (connected or the site's own), loads its owners once, and points
 * every API call at it. Pages get remounted (see App) when the league or format changes,
 * so they refetch with the new one. */
export function LeagueProvider({ children }: { children: ReactNode }) {
  const [league, setLeague] = useState<SavedLeague | null>(() => storage.current())
  const [recent, setRecent] = useState(() => storage.recent())
  const [siteTeam, setSiteTeam] = useState(() => localStorage.getItem(SITE_TEAM))
  const owners = useAsync(() => api.owners(league?.key), [league?.key])
  // While a new league loads, don't show the previous league's owners.
  const data = owners.loading ? undefined : owners.data

  const scoring = data?.scoring_format ?? league?.scoring ?? 'ppr'
  // Set before children render, so their first requests already use this league.
  setActiveLeague({ league: league?.key, scoring })

  const myTeamId = league ? league.myTeamId : siteTeam ?? data?.my_team_id ?? null
  const value = useMemo<LeagueState>(() => ({
    league,
    owners: data && { ...data, my_team_id: myTeamId },
    ownersError: owners.error,
    ownersLoading: owners.loading,
    scoring,
    platform: data?.platform ?? league?.platform,
    name: data?.league ?? league?.name,
    myTeamId,
    recent,
    connect(l) {
      storage.save(l)
      setLeague(l)
      setRecent(storage.recent())
    },
    useSiteLeague() {
      storage.save(null)
      setLeague(null)
    },
    setMyTeam(teamId) {
      if (league) {
        const l = { ...league, myTeamId: teamId }
        storage.save(l)
        setLeague(l)
        setRecent(storage.recent())
      } else {
        localStorage.setItem(SITE_TEAM, teamId)
        setSiteTeam(teamId)
      }
    },
    forget(key) {
      storage.forget(key)
      setRecent(storage.recent())
    },
  }), [league, data, myTeamId, owners.error, owners.loading, scoring, recent])

  return <LeagueContext.Provider value={value}>{children}</LeagueContext.Provider>
}
