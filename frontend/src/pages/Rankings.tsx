import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { RangeAxis, RangeBar, RangeKey } from '../components/charts'
import { OwnerFilterSelect, OwnerTag } from '../components/owners'
import { ErrorBox, Loading, PageTitle, PositionBadge, Segmented } from '../components/ui'
import { pts, useAsync } from '../hooks'
import { SCORING_ADJ, useLeague } from '../league'
import { matchesOwner, useOwners, type OwnerFilter } from '../owners'

const POSITIONS = ['ALL', 'QB', 'RB', 'WR', 'TE', 'K', 'DEF'] as const
const BAR_W = 300

export default function Rankings() {
  const [pos, setPos] = useState<(typeof POSITIONS)[number]>('ALL')
  const meta = useAsync(() => api.meta(), [])
  const [week, setWeek] = useState<number | undefined>()
  const [show, setShow] = useState<OwnerFilter>('all')
  const owners = useOwners().data
  const { scoring } = useLeague()
  // Filtering by owner happens here, so fetch deeper when it's on: the top 150 overall
  // might hold only a handful of free agents.
  const limit = show === 'all' ? 150 : 500
  const proj = useAsync(() => api.projections(week, pos === 'ALL' ? undefined : pos, limit), [week, pos, limit])
  const weeks = useMemo(() => {
    const first = meta.data?.next_week ?? 0
    return first ? Array.from({ length: 19 - first }, (_, i) => first + i) : []
  }, [meta.data])

  const rows = (proj.data ?? []).filter((r) => matchesOwner(owners, r.player_id, show)).slice(0, 150)
  const domain: [number, number] = [
    Math.min(0, ...rows.map((r) => r.quantiles['0.10'])),
    Math.max(10, ...rows.map((r) => r.quantiles['0.90'])),
  ]
  const shownWeek = rows[0]?.week ?? meta.data?.next_week

  return (
    <div>
      <PageTitle
        eyebrow={meta.data ? `${meta.data.season} season` : undefined}
        title={shownWeek ? `Week ${shownWeek} projections` : 'Weekly projections'}
        sub={`Projected ${SCORING_ADJ[scoring]} points with the range of likely outcomes. Hover a bar for details.`}
        actions={
          <>
            <Segmented label="Position" options={POSITIONS} value={pos} onChange={setPos} />
            <OwnerFilterSelect owners={owners} value={show} onChange={setShow} />
            <select className="input text-sm font-medium" value={shownWeek ?? ''} aria-label="Week"
              onChange={(e) => setWeek(Number(e.target.value))}>
              {weeks.map((w) => <option key={w} value={w}>Week {w}</option>)}
            </select>
          </>
        } />
      {proj.error && <ErrorBox error={proj.error} />}
      {!proj.data && !proj.error && <Loading label="Loading projections…" rows={10} />}
      {proj.data && (
        <div className="card overflow-hidden transition-opacity" style={{ opacity: proj.loading ? 0.55 : 1 }}>
          <div className="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3" style={{ borderColor: 'var(--border)' }}>
            <span className="muted text-sm"><strong className="text-[var(--text-primary)]">{rows.length}</strong> players</span>
            <RangeKey />
          </div>
          <div className="max-h-[70vh] overflow-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="w-12 py-2.5 pr-2 pl-5">#</th>
                  <th className="px-2 py-2.5">Player</th>
                  {owners && <th className="px-2 py-2.5">Manager</th>}
                  <th className="px-2 py-2.5">Opp</th>
                  <th className="px-2 py-2.5 text-right">Proj</th>
                  <th className="hidden px-2 py-2.5 text-right sm:table-cell">Floor–ceiling</th>
                  <th className="hidden px-5 py-1 md:table-cell"><RangeAxis domain={domain} width={BAR_W} /></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.player_id}>
                    <td className="faint tabular py-2 pr-2 pl-5 text-xs font-semibold">{i + 1}</td>
                    <td className="px-2 py-2">
                      <span className="flex items-center gap-2.5">
                        <PositionBadge pos={r.position} />
                        <Link to={`/player/${r.player_id}`} className="font-semibold hover:text-[var(--accent)]">{r.name}</Link>
                        <span className="faint text-xs font-medium">{r.team}</span>
                      </span>
                    </td>
                    {owners && <td className="px-2 py-2"><OwnerTag owners={owners} playerId={r.player_id} /></td>}
                    <td className="muted px-2 py-2 text-xs font-medium">{r.opponent ? `vs ${r.opponent}` : '–'}</td>
                    <td className="tabular px-2 py-2 text-right text-[15px] font-bold">{pts(r.mean)}</td>
                    <td className="muted tabular hidden px-2 py-2 text-right text-xs sm:table-cell">
                      {pts(r.quantiles['0.10'])}–{pts(r.quantiles['0.90'])}
                    </td>
                    <td className="hidden px-5 py-1 md:table-cell">
                      <RangeBar q={r.quantiles} mean={r.mean} domain={domain} width={BAR_W} label={r.name ?? undefined} />
                    </td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr><td colSpan={7} className="muted px-5 py-8 text-center text-sm">No projected players match this filter.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
