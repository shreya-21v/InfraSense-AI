import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  BarChart3,
  Compass,
  Activity,
  History,
  BookOpen,
  Cpu,
  PlusCircle,
} from 'lucide-react'
import { getHealth } from '../services/api'

export function Navbar() {
  const location = useLocation()
  const [engineActive, setEngineActive] = useState<boolean | null>(null)

  useEffect(() => {
    getHealth()
      .then((h) => setEngineActive(h.status === 'ok'))
      .catch(() => setEngineActive(false))
  }, [])

  const navLinks = [
    { to: '/', label: 'Overview', icon: BarChart3 },
    { to: '/facilities/new', label: 'New Facility', icon: PlusCircle },
    { to: '/map', label: 'Infrastructure Map', icon: Compass },
    { to: '/grid', label: 'Grid Analytics', icon: Activity },
    { to: '/history', label: 'History', icon: History },
    { to: '/regulatory', label: 'Regulatory Intel', icon: BookOpen },
  ]

  return (
    <header className="sticky top-0 z-50 border-b border-slate-800 bg-slate-950/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        {/* Brand */}
        <Link to="/" className="group flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-tr from-teal-500 to-cyan-500 text-slate-950 shadow-lg shadow-teal-500/20 transition-transform group-hover:scale-105">
            <Cpu className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-lg font-bold tracking-tight text-white">InfraSense</span>
              <span className="rounded border border-teal-500/30 bg-teal-500/10 px-1.5 py-0.5 text-xs font-semibold text-teal-400">
                AI
              </span>
            </div>
            <p className="-mt-1 hidden text-[11px] text-slate-400 sm:block">
              Energy, Grid & Infrastructure Screening
            </p>
          </div>
        </Link>

        {/* Navigation */}
        <nav className="flex items-center gap-1 sm:gap-2">
          {navLinks.map((link) => {
            const Icon = link.icon
            const isActive =
              link.to === '/' ? location.pathname === '/' : location.pathname.startsWith(link.to)
            return (
              <Link
                key={link.to}
                to={link.to}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors sm:px-3 sm:text-sm ${
                  isActive
                    ? 'border border-teal-500/30 bg-teal-500/15 text-teal-300'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
                }`}
              >
                <Icon className="h-4 w-4" />
                <span className="hidden md:inline">{link.label}</span>
              </Link>
            )
          })}
        </nav>

        {/* Status Indicator */}
        <div className="hidden lg:flex items-center gap-2 rounded-full border border-slate-800 bg-slate-900/80 px-3 py-1.5 text-xs text-slate-400">
          <span
            className={`h-2 w-2 rounded-full ${
              engineActive === null
                ? 'bg-slate-500'
                : engineActive
                  ? 'bg-emerald-400 animate-pulse'
                  : 'bg-red-500'
            }`}
          />
          <span>{engineActive ? 'Core Engine Active' : engineActive === false ? 'API Offline' : 'Connecting…'}</span>
        </div>
      </div>
    </header>
  )
}
