import { api } from '../api'
import { Meter, SeedHeatmap } from '../components/charts'
import { ErrorBox, Loading, PageTitle } from '../components/ui'
import { pct, pts, useAsync } from '../hooks'

export default function Playoffs() {
  const odds = useAsync(() => api.playoffOdds(10000), [])
  const o = odds.data
  const bracket = !!o && o.playoff_weeks.length > 0 && o.teams.some((t) => t.champion_prob != null)
  return (
    <div>
      <PageTitle title="Playoff odds"
        sub={o ? `${o.league} · ${o.n_sims.toLocaleString()} simulations · regular season: ${o.weeks_remaining.length ? `week${o.weeks_remaining.length > 1 ? 's' : ''} ${o.weeks_remaining.join(', ')} left` : 'complete'} · top ${o.playoff_teams} make it (tiebreak: ${o.tiebreaker.replace('_', ' ')})${bracket ? ` · playoffs weeks ${o.playoff_weeks.join(', ')}` : ''}` : 'Simulating the rest of the season…'} />
      {odds.error && <ErrorBox error={odds.error} />}
      {!o && !odds.error && <Loading label="Simulating 10,000 seasons…" />}
      {o && (
        <div className="space-y-5">
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="muted text-left text-xs">
                  <th className="px-4 py-2 font-medium">Team</th>
                  <th className="px-2 py-2 font-medium">Record</th>
                  <th className="px-2 py-2 text-right font-medium">PF</th>
                  <th className="px-2 py-2 font-medium">Make playoffs</th>
                  <th className="px-2 py-2 text-right font-medium">#1 seed</th>
                  {bracket && <th className="px-2 py-2 text-right font-medium">Reach final</th>}
                  {bracket && <th className="px-2 py-2 font-medium">Win title</th>}
                  <th className="px-2 py-2 text-right font-medium">Proj. wins</th>
                  <th className="px-4 py-2 text-right font-medium">Proj. pts left (reg. season)</th>
                </tr>
              </thead>
              <tbody>
                {o.teams.map((t) => (
                  <tr key={t.team_id} className="border-t" style={{ borderColor: 'var(--grid)' }}>
                    <td className="px-4 py-2 font-medium">{t.name}</td>
                    <td className="tabular px-2 py-2">{t.wins}-{t.losses}{t.ties ? `-${t.ties}` : ''}</td>
                    <td className="tabular px-2 py-2 text-right">{pts(t.points_for)}</td>
                    <td className="px-2 py-2"><Meter value={t.playoff_prob} /></td>
                    <td className="tabular px-2 py-2 text-right">{pct(t.first_seed_prob)}</td>
                    {bracket && <td className="tabular px-2 py-2 text-right">{pct(t.finals_prob ?? 0)}</td>}
                    {bracket && <td className="px-2 py-2"><Meter value={t.champion_prob ?? 0} width={90} /></td>}
                    <td className="tabular px-2 py-2 text-right">{t.expected_wins.toFixed(1)}</td>
                    <td className="tabular px-4 py-2 text-right">{pts(t.ros_points_mean)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="card p-5">
            <h2 className="font-semibold">Final seed distribution</h2>
            <p className="muted mb-3 text-xs">Share of simulations each team finishes in each seed. Seeds left of the line make the playoffs. Hover a cell for its exact value.</p>
            <SeedHeatmap rows={o.teams.map((t) => ({ name: t.name, dist: t.seed_dist }))} playoffTeams={o.playoff_teams} />
          </div>
        </div>
      )}
    </div>
  )
}
