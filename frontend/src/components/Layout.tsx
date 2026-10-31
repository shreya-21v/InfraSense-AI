import { Suspense } from 'react'
import { Link, Outlet } from 'react-router-dom'
import { ShieldAlert } from 'lucide-react'
import { Navbar } from './Navbar'

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-950 font-sans text-slate-100">
      <Navbar />

      <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">
        <Suspense
          fallback={
            <div className="flex items-center justify-center py-20 text-sm text-slate-400">
              <span className="mr-2 inline-block h-4 w-4 animate-spin rounded-full border-2 border-teal-400 border-t-transparent" />
              Loading InfraSense AI…
            </div>
          }
        >
          <Outlet />
        </Suspense>
      </main>

      {/* Global Footer with Strict Engineering Disclaimers */}
      <footer className="border-t border-slate-900 bg-slate-950/90 py-6 text-xs text-slate-500">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-4 sm:flex-row sm:px-6 lg:px-8">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-500" />
            <span>
              <strong className="text-slate-400">InfraSense AI</strong> — Preliminary decision-support tool. Not a utility sanction, electrical clearance, or connection guarantee.
            </span>
          </div>
          <div className="flex items-center gap-4 text-slate-400">
            <Link to="/map" className="transition-colors hover:text-slate-200">
              Infrastructure Map
            </Link>
            <Link to="/grid" className="transition-colors hover:text-slate-200">
              Grid Analytics
            </Link>
            <Link to="/regulatory" className="transition-colors hover:text-slate-200">
              Regulatory Intel
            </Link>
            <span className="rounded bg-slate-900 px-2 py-0.5 text-[11px] text-teal-400 border border-slate-800">
              Deterministic Engine
            </span>
          </div>
        </div>
      </footer>
    </div>
  )
}
