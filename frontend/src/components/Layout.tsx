import { NavLink, Outlet } from 'react-router-dom'

const links = [
  { to: '/', label: 'Overview' },
  { to: '/facilities/new', label: 'New facility' },
  { to: '/map', label: 'Infrastructure map' },
  { to: '/grid', label: 'Grid analytics' },
  { to: '/history', label: 'Assessment history' },
  { to: '/regulatory', label: 'Regulatory intel' },
]

export function Layout() {
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
      <aside className="border-b border-slate-800 bg-slate-950/90 p-5 lg:border-b-0 lg:border-r">
        <p className="text-xs font-semibold tracking-[0.2em] text-teal-400 uppercase">
          InfraSense AI
        </p>
        <h1 className="mt-2 text-lg font-semibold text-slate-100">
          Location feasibility
        </h1>
        <p className="mt-2 text-xs leading-5 text-slate-400">
          Preliminary decision support. Not a utility, not an official approval.
        </p>
        <nav className="mt-6 flex flex-wrap gap-2 lg:flex-col">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.to === '/'}
              className={({ isActive }) =>
                `rounded-lg px-3 py-2 text-sm ${
                  isActive
                    ? 'bg-teal-400/15 text-teal-200'
                    : 'text-slate-300 hover:bg-slate-800'
                }`
              }
            >
              {link.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 p-4 sm:p-8">
        <Outlet />
      </main>
    </div>
  )
}
