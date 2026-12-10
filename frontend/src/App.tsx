import { NavLink, Route, Routes } from 'react-router-dom'
import { TooltipProvider } from './components/Tooltip'
import Player from './pages/Player'
import Playoffs from './pages/Playoffs'
import Rankings from './pages/Rankings'
import StartSit from './pages/StartSit'
import Trade from './pages/Trade'

const NAV = [
  ['/', 'Projections'],
  ['/player', 'Players'],
  ['/start-sit', 'Start / sit'],
  ['/trade', 'Trade'],
  ['/playoffs', 'Playoff odds'],
] as const

export default function App() {
  return (
    <TooltipProvider>
      <header className="border-b" style={{ borderColor: 'var(--border)', background: 'var(--surface-1)' }}>
        <nav className="mx-auto flex max-w-6xl flex-wrap items-center gap-1 px-4 py-3">
          <span className="mr-4 font-semibold">FF Projections</span>
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'}
              className="rounded-md px-3 py-1.5 text-sm"
              style={({ isActive }) => isActive
                ? { background: 'var(--page)', color: 'var(--text-primary)', fontWeight: 600 }
                : { color: 'var(--text-secondary)' }}>
              {label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        <Routes>
          <Route path="/" element={<Rankings />} />
          <Route path="/player" element={<Player />} />
          <Route path="/player/:id" element={<Player />} />
          <Route path="/start-sit" element={<StartSit />} />
          <Route path="/trade" element={<Trade />} />
          <Route path="/playoffs" element={<Playoffs />} />
        </Routes>
      </main>
    </TooltipProvider>
  )
}
