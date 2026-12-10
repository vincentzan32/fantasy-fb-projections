import { useState } from 'react'
import { api, type LeagueTeam, type TradeResult, type TradeSide } from '../api'
import { ErrorBox, Loading, PageTitle, PositionBadge } from '../components/ui'
import { pct, pts, useAsync } from '../hooks'

export default function Trade() {
  const league = useAsync(() => api.league(), [])
  const [ta, setTa] = useState('')
  const [tb, setTb] = useState('')
  const [give, setGive] = useState<Record<string, Set<string>>>({})
  const [result, setResult] = useState<TradeResult | null>(null)
  const [err, setErr] = useState<Error | null>(null)
  const [busy, setBusy] = useState(false)

  if (league.error) return <><PageTitle title="Trade evaluator" /><ErrorBox error={league.error} /></>
  if (!league.data) return <><PageTitle title="Trade evaluator" /><Loading /></>
  const teams = league.data.teams
  const teamA = teams.find((t) => t.team_id === ta)
  const teamB = teams.find((t) => t.team_id === tb)

  const toggle = (team: string, pid: string) => {
    setResult(null)
    setGive((g) => {
      const s = new Set(g[team] ?? [])
      if (s.has(pid)) s.delete(pid)
      else s.add(pid)
      return { ...g, [team]: s }
    })
  }
  const aGives = [...(give[ta] ?? [])]
  const bGives = [...(give[tb] ?? [])]

  const evaluate = async () => {
    setBusy(true)
    setErr(null)
    try {
      setResult(await api.trade({ team_a: ta, team_b: tb, a_gives: aGives, b_gives: bGives }))
    } catch (e) {
      setErr(e as Error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <PageTitle title="Trade evaluator"
        sub="Simulates the rest of the season, playoffs included, before and after the trade, with the same random draws in both worlds." />
      {league.data.notes.map((n) => (
        <p key={n} className="card mb-3 px-4 py-2 text-sm" role="note">Note: {n}</p>
      ))}
      <div className="grid gap-4 md:grid-cols-2">
        <TeamPicker label="Team A" teams={teams} value={ta} exclude={tb} onChange={(v) => { setTa(v); setResult(null) }}
          team={teamA} selected={give[ta]} onToggle={(pid) => toggle(ta, pid)} />
        <TeamPicker label="Team B" teams={teams} value={tb} exclude={ta} onChange={(v) => { setTb(v); setResult(null) }}
          team={teamB} selected={give[tb]} onToggle={(pid) => toggle(tb, pid)} />
      </div>
      <div className="mt-4 flex items-center gap-3">
        <button className="btn" disabled={!ta || !tb || !aGives.length || !bGives.length || busy} onClick={evaluate}>
          {busy ? 'Simulating…' : 'Evaluate trade'}
        </button>
        <span className="muted text-xs">Check the players each team gives up.</span>
      </div>
      {err && <div className="mt-4"><ErrorBox error={err} /></div>}
      {result && (
        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <SideResult side={result.team_a} />
          <SideResult side={result.team_b} />
          <p className="muted text-xs md:col-span-2">
            {result.n_sims.toLocaleString()} simulations of weeks {result.weeks.join(', ')}. Lineups are set by projection each week.
          </p>
        </div>
      )}
    </div>
  )
}

function TeamPicker({ label, teams, value, exclude, onChange, team, selected, onToggle }: {
  label: string; teams: LeagueTeam[]; value: string; exclude: string; onChange: (v: string) => void
  team?: LeagueTeam; selected?: Set<string>; onToggle: (pid: string) => void
}) {
  return (
    <div className="card p-4">
      <select className="input mb-3 w-full" value={value} onChange={(e) => onChange(e.target.value)} aria-label={label}>
        <option value="">{label}…</option>
        {teams.filter((t) => t.team_id !== exclude).map((t) => <option key={t.team_id} value={t.team_id}>{t.name}</option>)}
      </select>
      {team && (
        <ul className="space-y-0.5 text-sm">
          {team.roster.map((p) => (
            <li key={p.player_id}>
              <label className="flex cursor-pointer items-center gap-2 rounded px-1 py-1 hover:bg-black/5 dark:hover:bg-white/5">
                <input type="checkbox" checked={selected?.has(p.player_id) ?? false} onChange={() => onToggle(p.player_id)} />
                <PositionBadge pos={p.position} />
                <span>{p.name}</span>
                {p.out_this_week && <span className="text-xs font-semibold" style={{ color: 'var(--critical)' }}>OUT</span>}
                <span className="muted tabular ml-auto text-xs">{p.next_week_mean != null ? `${pts(p.next_week_mean)} proj` : 'no proj'}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Delta({ value, fmt }: { value: number; fmt: (v: number) => string }) {
  const up = value > 0.0005
  const down = value < -0.0005
  return (
    <span className="tabular font-semibold" style={{ color: up ? 'var(--good)' : down ? 'var(--critical)' : 'var(--text-secondary)' }}>
      {up ? '▲ +' : down ? '▼ −' : ''}{fmt(Math.abs(value))}
    </span>
  )
}

function SideResult({ side }: { side: TradeSide }) {
  return (
    <div className="card p-5">
      <h3 className="font-semibold">{side.name}</h3>
      <dl className={`mt-3 grid gap-4 text-sm ${side.champion_prob_after != null ? 'grid-cols-3' : 'grid-cols-2'}`}>
        {side.champion_prob_after != null && side.champion_prob_before != null && (
          <div>
            <dt className="muted text-xs">Title odds</dt>
            <dd className="mt-1 text-2xl font-semibold">{pct(side.champion_prob_after, 1)}</dd>
            <dd className="text-xs"><Delta value={side.champion_prob_after - side.champion_prob_before} fmt={(v) => `${(v * 100).toFixed(1)} pts`} /> <span className="muted">from {pct(side.champion_prob_before, 1)}</span></dd>
          </div>
        )}
        <div>
          <dt className="muted text-xs">Playoff odds</dt>
          <dd className="mt-1 text-2xl font-semibold">{pct(side.playoff_prob_after)}</dd>
          <dd className="text-xs"><Delta value={side.playoff_prob_delta} fmt={(v) => `${(v * 100).toFixed(1)} pts`} /> <span className="muted">from {pct(side.playoff_prob_before)}</span></dd>
        </div>
        <div>
          <dt className="muted text-xs">Rest-of-season points</dt>
          <dd className="mt-1 text-2xl font-semibold">{pts(side.ros_points_after)}</dd>
          <dd className="text-xs"><Delta value={side.ros_points_delta} fmt={pts} /> <span className="muted">from {pts(side.ros_points_before)}</span></dd>
        </div>
      </dl>
    </div>
  )
}
