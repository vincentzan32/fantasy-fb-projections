// Typed client for the FastAPI backend. Types mirror src/ffproj/api/schemas.py.

const BASE = import.meta.env.VITE_API_URL || '/api'

export type Quantiles = Record<'0.05' | '0.10' | '0.25' | '0.50' | '0.75' | '0.90' | '0.95', number>

export interface Projection {
  player_id: string
  name: string | null
  position: string
  team: string | null
  opponent: string | null
  season: number
  week: number
  mean: number
  quantiles: Quantiles
}

export interface GamePoints { season: number; week: number; opponent: string | null; points: number }
export interface PlayerDetail { projection: Projection | null; upcoming: Projection[]; recent: GamePoints[] }
export interface PlayerHit { player_id: string; name: string; position: string; team: string | null }
export interface Range { mean: number; p10: number; p50: number; p90: number }

export interface StartSit {
  week: number
  a: Projection
  b: Projection
  p_a: number
  p_b: number
  a_range: Range
  b_range: Range
  margin: Range
  n_sims: number
}

export interface RosterPlayer {
  player_id: string
  name: string | null
  position: string | null
  team: string | null
  next_week_mean: number | null
  out_this_week: boolean
}

export interface LeagueTeam {
  team_id: string
  name: string
  wins: number
  losses: number
  ties: number
  points_for: number
  roster: RosterPlayer[]
}

export interface LeagueInfo {
  name: string
  season: number
  current_week: number
  regular_season_weeks: number
  playoff_teams: number
  slots: Record<string, number>
  teams: LeagueTeam[]
  unmatched_players: Record<string, string>[]
  notes: string[]
}

export interface TeamOdds {
  team_id: string
  name: string
  wins: number
  losses: number
  ties: number
  points_for: number
  playoff_prob: number
  first_seed_prob: number
  expected_wins: number
  expected_seed: number
  ros_points_mean: number
  seed_dist: number[]
  finals_prob: number | null
  champion_prob: number | null
}

export interface PlayoffOdds {
  league: string
  season: number
  weeks_remaining: number[]
  playoff_teams: number
  tiebreaker: string
  n_sims: number
  playoff_weeks: number[]
  teams: TeamOdds[]
}

export interface TradeSide {
  team_id: string
  name: string
  ros_points_before: number
  ros_points_after: number
  ros_points_delta: number
  playoff_prob_before: number
  playoff_prob_after: number
  playoff_prob_delta: number
  champion_prob_before: number | null
  champion_prob_after: number | null
}
export interface TradeResult { team_a: TradeSide; team_b: TradeSide; weeks: number[]; n_sims: number }

export interface Meta {
  season: number
  next_week: number
  model_version: string | null
  projections_updated: string | null
  league_configured: boolean
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail)
  }
  return res.json() as Promise<T>
}

const qs = (params: Record<string, string | number | undefined>) => {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const api = {
  meta: () => request<Meta>('/meta'),
  projections: (week?: number, position?: string, limit = 150) =>
    request<Projection[]>(`/projections${qs({ week, position, limit })}`),
  search: (q: string, week?: number) => request<PlayerHit[]>(`/players/search${qs({ q, week })}`),
  player: (id: string, week?: number) =>
    request<PlayerDetail>(`/players/${encodeURIComponent(id)}/projection${qs({ week })}`),
  startSit: (a: string, b: string, week?: number) =>
    request<StartSit>(`/startsit${qs({ a, b, week })}`),
  league: () => request<LeagueInfo>('/league'),
  playoffOdds: (n_sims = 10000) => request<PlayoffOdds>(`/league/playoff-odds${qs({ n_sims })}`),
  trade: (body: { team_a: string; team_b: string; a_gives: string[]; b_gives: string[] }) =>
    request<TradeResult>('/trade/evaluate', { method: 'POST', body: JSON.stringify(body) }),
}
