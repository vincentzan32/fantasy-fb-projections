import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { RangeAxis, RangeBar, RangeKey } from '../components/charts'
import { ErrorBox, Loading, PageTitle, PositionBadge } from '../components/ui'
import { pts, useAsync } from '../hooks'

const POSITIONS = ['ALL', 'QB', 'RB', 'WR', 'TE']

export default function Rankings() {
  const [pos, setPos] = useState('ALL')
  const meta = useAsync(() => api.meta(), [])
  const [week, setWeek] = useState<number | undefined>()
  const proj = useAsync(() => api.projections(week, pos === 'ALL' ? undefined : pos, 150), [week, pos])
  const weeks = useMemo(() => {
    const first = meta.data?.next_week ?? 0
    return first ? Array.from({ length: 19 - first }, (_, i) => first + i) : []
  }, [meta.data])

  const rows = proj.data ?? []
  const domain: [number, number] = [
    Math.min(0, ...rows.map((r) => r.quantiles['0.10'])),
    Math.max(10, ...rows.map((r) => r.quantiles['0.90'])),
  ]
  const shownWeek = rows[0]?.week ?? meta.data?.next_week

  return (
    <div>
      <PageTitle title="Weekly projections"
        sub={<>Full-PPR projections with the range of likely outcomes. Model {meta.data?.model_version ?? '…'}.</>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="flex gap-1" role="tablist">
          {POSITIONS.map((p) => (
            <button key={p} role="tab" aria-selected={pos === p} onClick={() => setPos(p)}
              className="rounded-md px-3 py-1.5 text-sm font-medium"
              style={pos === p ? { background: 'var(--series-1)', color: '#fff' } : { color: 'var(--text-secondary)' }}>
              {p}
            </button>
          ))}
        </div>
        <select className="input text-sm" value={shownWeek ?? ''} aria-label="Week"
          onChange={(e) => setWeek(Number(e.target.value))}>
          {weeks.map((w) => <option key={w} value={w}>Week {w}</option>)}
        </select>
        <RangeKey />
      </div>
      {proj.error && <ErrorBox error={proj.error} />}
      {!proj.data && !proj.error && <Loading />}
      {proj.data && (
        <div className="card overflow-x-auto" style={{ opacity: proj.loading ? 0.6 : 1 }}>
          <table className="w-full text-sm">
            <thead>
              <tr className="muted text-left text-xs">
                <th className="px-4 py-2 font-medium">#</th>
                <th className="px-2 py-2 font-medium">Player</th>
                <th className="px-2 py-2 font-medium">Opp</th>
                <th className="px-2 py-2 text-right font-medium">Proj</th>
                <th className="px-2 py-2 text-right font-medium">80% range</th>
                <th className="px-4 py-1 font-medium"><RangeAxis domain={domain} /></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.player_id} className="border-t" style={{ borderColor: 'var(--grid)' }}>
                  <td className="muted tabular px-4 py-1.5">{i + 1}</td>
                  <td className="px-2 py-1.5">
                    <span className="flex items-center gap-2">
                      <PositionBadge pos={r.position} />
                      <Link to={`/player/${r.player_id}`} className="font-medium hover:underline">{r.name}</Link>
                      <span className="muted text-xs">{r.team}</span>
                    </span>
                  </td>
                  <td className="muted px-2 py-1.5">{r.opponent}</td>
                  <td className="tabular px-2 py-1.5 text-right font-semibold">{pts(r.mean)}</td>
                  <td className="muted tabular px-2 py-1.5 text-right text-xs">
                    {pts(r.quantiles['0.10'])}–{pts(r.quantiles['0.90'])}
                  </td>
                  <td className="px-4 py-1">
                    <RangeBar q={r.quantiles} mean={r.mean} domain={domain} label={r.name ?? undefined} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
