import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { GamesChart, RangeAxis, RangeBar, RangeKey } from '../components/charts'
import { ErrorBox, Loading, PageTitle, PlayerSearch, PositionBadge } from '../components/ui'
import { pts, useAsync } from '../hooks'

export default function Player() {
  const { id } = useParams()
  const nav = useNavigate()
  const detail = useAsync(() => (id ? api.player(id) : Promise.resolve(undefined)), [id])
  const d = detail.data
  const head = d?.projection ?? d?.upcoming[0]
  const domain: [number, number] = [
    Math.min(0, ...(d?.upcoming ?? []).map((u) => u.quantiles['0.10'])),
    Math.max(10, ...(d?.upcoming ?? []).map((u) => u.quantiles['0.90'])),
  ]

  return (
    <div>
      <PageTitle title={head?.name ?? 'Player'} sub={head && <span className="flex items-center gap-2"><PositionBadge pos={head.position} />{head.team}</span>} />
      <div className="mb-6"><PlayerSearch onSelect={(p) => nav(`/player/${p.player_id}`)} /></div>
      {!id && <p className="muted text-sm">Search for a player to see their projection.</p>}
      {detail.error && <ErrorBox error={detail.error} />}
      {id && !d && !detail.error && <Loading />}
      {d && head && (
        <div className="grid gap-5 lg:grid-cols-2">
          <section className="card p-5">
            <p className="muted text-sm">Week {head.week} vs {head.opponent}</p>
            <p className="mt-1 text-5xl font-semibold">{pts(head.mean)}</p>
            <p className="muted mt-1 text-sm">
              projected points · 80% of outcomes between {pts(head.quantiles['0.10'])} and {pts(head.quantiles['0.90'])}
            </p>
            <div className="mt-4"><RangeAxis domain={domain} width={340} /><RangeBar q={head.quantiles} mean={head.mean} domain={domain} width={340} label={`Week ${head.week}`} /></div>
            <div className="mt-2"><RangeKey /></div>
          </section>
          <section className="card p-5">
            <h2 className="font-semibold">Recent games</h2>
            <p className="muted mb-2 text-xs">Full-PPR points, last {d.recent.length} games played</p>
            {d.recent.length ? <GamesChart games={d.recent} /> : <p className="muted text-sm">No games yet.</p>}
            <details className="mt-2 text-sm">
              <summary className="muted cursor-pointer text-xs">Show as table</summary>
              <table className="mt-2 w-full text-sm">
                <tbody>
                  {d.recent.map((g) => (
                    <tr key={`${g.season}-${g.week}`}><td className="muted">{g.season} W{g.week}</td><td>vs {g.opponent}</td><td className="tabular text-right">{pts(g.points)}</td></tr>
                  ))}
                </tbody>
              </table>
            </details>
          </section>
          <section className="card p-5 lg:col-span-2">
            <h2 className="mb-3 font-semibold">Rest of season</h2>
            <table className="w-full text-sm">
              <thead><tr className="muted text-left text-xs"><th className="py-1 font-medium">Week</th><th className="font-medium">Opp</th><th className="text-right font-medium">Proj</th><th className="text-right font-medium">80% range</th><th className="px-4 font-medium"><RangeAxis domain={domain} /></th></tr></thead>
              <tbody>
                {d.upcoming.map((u) => (
                  <tr key={u.week} className="border-t" style={{ borderColor: 'var(--grid)' }}>
                    <td className="py-1.5">{u.week}</td>
                    <td className="muted">{u.opponent}</td>
                    <td className="tabular text-right font-semibold">{pts(u.mean)}</td>
                    <td className="muted tabular text-right text-xs">{pts(u.quantiles['0.10'])}–{pts(u.quantiles['0.90'])}</td>
                    <td className="px-4"><RangeBar q={u.quantiles} mean={u.mean} domain={domain} label={`Week ${u.week}`} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted mt-2 text-xs">Weeks missing from this list are byes, or weeks the player isn't on an active roster.</p>
          </section>
        </div>
      )}
    </div>
  )
}
