import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, type PlayerHit } from '../api'
import { RangeAxis, RangeBar } from '../components/charts'
import { ErrorBox, Loading, PageTitle, PlayerSearch } from '../components/ui'
import { pct, pts, useAsync } from '../hooks'

export default function StartSit() {
  // Selected players live in the URL (?a=&b=) so a comparison can be shared as a link.
  const [params, setParams] = useSearchParams()
  const a = params.get('a')
  const b = params.get('b')
  // Names of players picked in this session, so a pick shows immediately (before both are
  // chosen). Players arriving via a shared link are resolved from the API below.
  const [picked, setPicked] = useState<Record<string, PlayerHit>>({})
  const meta = useAsync(() => api.meta(), [])
  const setSlot = (key: 'a' | 'b', p: PlayerHit | null) => {
    if (p) setPicked((m) => ({ ...m, [p.player_id]: p }))
    const next = new URLSearchParams(params)
    if (p) next.set(key, p.player_id)
    else next.delete(key)
    setParams(next)
  }
  const res = useAsync(() => (a && b ? api.startSit(a, b) : Promise.resolve(undefined)), [a, b])
  const r = res.data
  const hitA = useHit(a, picked)
  const hitB = useHit(b, picked)
  const domain: [number, number] = r
    ? [Math.min(0, r.a.quantiles['0.10'], r.b.quantiles['0.10']), Math.max(r.a.quantiles['0.90'], r.b.quantiles['0.90']) * 1.05]
    : [0, 30]
  const pick = r && (r.p_a >= r.p_b ? r.a : r.b)

  return (
    <div>
      <PageTitle title="Start / sit" sub="Who scores more this week? 10,000 simulated games from each player's projected distribution." />
      <div className="mb-6 grid gap-3 sm:grid-cols-2">
        <Slot color="var(--series-1)" label="Player A"><PlayerSearch value={hitA} onSelect={(p) => setSlot('a', p)} onClear={() => setSlot('a', null)} week={meta.data?.next_week} placeholder="Player A" /></Slot>
        <Slot color="var(--series-2)" label="Player B"><PlayerSearch value={hitB} onSelect={(p) => setSlot('b', p)} onClear={() => setSlot('b', null)} week={meta.data?.next_week} placeholder="Player B" /></Slot>
      </div>
      {res.error && <ErrorBox error={res.error} />}
      {a && b && !r && !res.error && <Loading label="Simulating…" />}
      {(!a || !b) && <p className="muted text-sm">Pick {!a && !b ? 'two players' : 'one more player'} to compare.</p>}
      {r && pick && (
        <div className="card p-6" style={{ opacity: res.loading ? 0.6 : 1 }}>
          <p className="muted text-sm">Week {r.week} · start</p>
          <p className="mt-1 text-3xl font-semibold">{pick.name}</p>
          <p className="muted mt-1 text-sm">
            outscores {(pick === r.a ? r.b : r.a).name} in <strong style={{ color: 'var(--text-primary)' }}>{pct(Math.max(r.p_a, r.p_b), 1)}</strong> of simulations
            {Math.abs(r.p_a - 0.5) < 0.05 && ' (close to a coin flip)'}
          </p>

          <div className="mt-6 space-y-3">
            <div className="flex gap-4"><span className="w-44" /><RangeAxis domain={domain} width={360} /></div>
            {[{ p: r.a, prob: r.p_a, color: 'var(--series-1)' }, { p: r.b, prob: r.p_b, color: 'var(--series-2)' }].map(({ p, prob, color }) => (
              <div key={p.player_id} className="flex flex-wrap items-center gap-4">
                <span className="flex w-44 items-center gap-2 text-sm">
                  <svg width={10} height={10} aria-hidden><circle cx={5} cy={5} r={4} fill={color} /></svg>
                  <span className="truncate font-medium">{p.name}</span>
                </span>
                <RangeBar q={p.quantiles} mean={p.mean} domain={domain} width={360} color={color} label={p.name ?? undefined} />
                <span className="tabular text-sm">{pts(p.mean)} proj · {pct(prob)} win</span>
              </div>
            ))}
          </div>
          <p className="muted mt-4 text-xs">
            Bars: 50% and 80% outcome ranges; dot: mean projection. vs {r.a.opponent} / {r.b.opponent}. Expected margin {pts(Math.abs(r.margin.mean))} pts.
          </p>
        </div>
      )}
    </div>
  )
}

/** PlayerHit for an id: from this session's picks, else looked up (shared links). */
function useHit(id: string | null, picked: Record<string, PlayerHit>): PlayerHit | null {
  const known = id ? picked[id] : undefined
  const fetched = useAsync(async () => {
    if (!id || known) return null
    const d = await api.player(id)
    const p = d.projection ?? d.upcoming[0]
    return p ? { player_id: id, name: p.name ?? id, position: p.position, team: p.team } : null
  }, [id, !!known])
  return known ?? fetched.data ?? null
}

function Slot({ color, label, children }: { color: string; label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="muted mb-1 flex items-center gap-1.5 text-xs font-medium">
        <svg width={10} height={10} aria-hidden><circle cx={5} cy={5} r={4} fill={color} /></svg>{label}
      </div>
      {children}
    </div>
  )
}
