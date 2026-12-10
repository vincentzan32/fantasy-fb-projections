import { api } from '../api'
import { Meter, SeedHeatmap } from '../components/charts'
import { ErrorBox, Loading, PageTitle } from '../components/ui'
import { pct, pts, useAsync } from '../hooks'

export default function Playoffs() {
  const odds = useAsync(() => api.playoffOdds(10000), [])
  const o = odds.data
  const bracket = !!o && o.playoff_weeks.length > 0 && o.teams.some((t) => t.champion_prob != null)
  const favorite = bracket && o ? o.teams[0] : null
  return (
    <div>
      <PageTitle eyebrow={o?.league} title="Playoff odds"
        sub={o ? <>
          {o.n_sims.toLocaleString()} simulated seasons · regular season {o.weeks_remaining.length
            ? `week${o.weeks_remaining.length > 1 ? 's' : ''} ${o.weeks_remaining.join(', ')} left` : 'complete'} · top {o.playoff_teams} make
          it (tiebreak: {o.tiebreaker.replace('_', ' ')}){bracket && <> · playoffs weeks {o.playoff_weeks.join(', ')}</>}
        </> : 'Simulating the rest of the season…'} />
      {odds.error && <ErrorBox error={odds.error} />}
      {!o && !odds.error && <Loading label="Simulating 10,000 seasons…" rows={8} />}
      {o && (
        <div className="space-y-5">
          {favorite && favorite.champion_prob != null && (
            <div className="grid gap-4 sm:grid-cols-3">
              <Highlight label="Title favorite" value={favorite.name} sub={`${pct(favorite.champion_prob)} to win it all`} />
              <Highlight label="Clinched playoffs" value={String(o.teams.filter((t) => t.playoff_prob >= 0.9995).length)}
                sub={`of ${o.playoff_teams} spots`} />
              <Highlight label="Bubble teams" value={String(o.teams.filter((t) => t.playoff_prob > 0.0005 && t.playoff_prob < 0.9995).length)}
                sub="still fighting for a spot" />
            </div>
          )}
          <div className="card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th className="py-2.5 pr-2 pl-5">Team</th>
                    <th className="px-2">Record</th>
                    <th className="px-2 text-right">PF</th>
                    <th className="px-2">Make playoffs</th>
                    <th className="px-2 text-right">#1 seed</th>
                    {bracket && <th className="px-2 text-right">Reach final</th>}
                    {bracket && <th className="px-2">Win title</th>}
                    <th className="px-2 text-right">Proj. wins</th>
                    <th className="pr-5 pl-2 text-right">Pts left</th>
                  </tr>
                </thead>
                <tbody>
                  {o.teams.map((t, i) => (
                    <tr key={t.team_id}>
                      <td className="py-2.5 pr-2 pl-5">
                        <span className="flex items-center gap-3">
                          <span className="faint tabular w-4 text-xs font-semibold">{i + 1}</span>
                          <span className="font-semibold">{t.name}</span>
                        </span>
                      </td>
                      <td className="tabular px-2 font-medium">{t.wins}-{t.losses}{t.ties ? `-${t.ties}` : ''}</td>
                      <td className="muted tabular px-2 text-right">{pts(t.points_for)}</td>
                      <td className="px-2"><Meter value={t.playoff_prob} width={90} /></td>
                      <td className="muted tabular px-2 text-right">{pct(t.first_seed_prob)}</td>
                      {bracket && <td className="muted tabular px-2 text-right">{pct(t.finals_prob ?? 0)}</td>}
                      {bracket && <td className="px-2"><Meter value={t.champion_prob ?? 0} width={90} /></td>}
                      <td className="muted tabular px-2 text-right">{t.expected_wins.toFixed(1)}</td>
                      <td className="muted tabular pr-5 pl-2 text-right" title="Projected points over the rest of the regular season">{pts(t.ros_points_mean)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="card p-6">
            <h2 className="font-semibold">Final seed distribution</h2>
            <p className="muted mb-4 text-xs">Share of simulations each team finishes in each seed. Seeds left of the line make the playoffs. Hover a cell for its exact value.</p>
            <SeedHeatmap rows={o.teams.map((t) => ({ name: t.name, dist: t.seed_dist }))} playoffTeams={o.playoff_teams} />
          </div>
        </div>
      )}
    </div>
  )
}

function Highlight({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="card px-5 py-4">
      <div className="eyebrow">{label}</div>
      <div className="mt-1 truncate text-xl font-bold tracking-tight">{value}</div>
      <div className="muted text-xs">{sub}</div>
    </div>
  )
}
