import { NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import { LeagueSwitcher } from './components/LeagueSwitcher'
import { TooltipProvider } from './components/Tooltip'
import { Logo, ThemeToggle } from './components/ui'
import { useAsync } from './hooks'
import { useLeague } from './league'
import Advisor from './pages/Advisor'
import Player from './pages/Player'
import Playoffs from './pages/Playoffs'
import Rankings from './pages/Rankings'
import StartSit from './pages/StartSit'
import Trade from './pages/Trade'

const NAV = [
  ['/', 'Projections'],
  ['/player', 'Players'],
  ['/start-sit', 'Start / Sit'],
  ['/trade', 'Trade'],
  ['/playoffs', 'Playoffs'],
  ['/advisor', 'Advisor'],
] as const

export default function App() {
  const meta = useAsync(() => api.meta(), [])
  const lg = useLeague()
  return (
    <TooltipProvider>
      <header className="sticky top-0 z-40 border-b backdrop-blur-xl"
        style={{ borderColor: 'var(--border)', background: 'color-mix(in srgb, var(--page) 78%, transparent)' }}>
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-2.5">
          <NavLink to="/" className="mr-3 flex items-center gap-2.5">
            <Logo />
            <span className="hidden text-[15px] font-bold tracking-tight sm:inline">FF Projections</span>
          </NavLink>
          <nav className="-mx-1 flex flex-1 gap-0.5 overflow-x-auto px-1">
            {NAV.map(([to, label]) => (
              <NavLink key={to} to={to} end={to === '/'}
                className={({ isActive }) =>
                  `whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${isActive
                    ? 'bg-[var(--accent-soft)] text-[var(--accent-ink)]'
                    : 'text-[var(--text-secondary)] hover:bg-[var(--hover)] hover:text-[var(--text-primary)]'}`}>
                {label}
              </NavLink>
            ))}
          </nav>
          <LeagueSwitcher siteLeague={meta.data?.default_league} />
          {meta.data && (
            <span className="hidden items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium xl:inline-flex"
              style={{ borderColor: 'var(--border)' }} title={`Model ${meta.data.model_version}, updated ${meta.data.projections_updated}`}>
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: 'var(--good)' }} aria-hidden />
              {meta.data.season} · Week {meta.data.next_week}
            </span>
          )}
          <ThemeToggle />
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 pt-8 pb-16">
        {/* A new league or scoring format remounts the pages, so they refetch for it. */}
        <div className="fade-up" key={`${lg.league?.key ?? 'site'}|${lg.scoring}`}>
          <Routes>
            <Route path="/" element={<Rankings />} />
            <Route path="/player" element={<Player />} />
            <Route path="/player/:id" element={<Player />} />
            <Route path="/start-sit" element={<StartSit />} />
            <Route path="/trade" element={<Trade />} />
            <Route path="/playoffs" element={<Playoffs />} />
            <Route path="/advisor" element={<Advisor />} />
          </Routes>
        </div>
      </main>
      <footer className="faint mx-auto max-w-6xl border-t px-4 py-6 text-xs" style={{ borderColor: 'var(--border)' }}>
        Projections from a LightGBM model trained on 2018–2025 NFL data (nflverse). Odds from 10,000 Monte Carlo simulations.
        {meta.data && <> Model {meta.data.model_version}.</>}
      </footer>
    </TooltipProvider>
  )
}
