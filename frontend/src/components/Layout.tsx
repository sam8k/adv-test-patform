import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { clsx } from 'clsx'
import { useQuery } from '@tanstack/react-query'
import { getRun } from '../api/client.ts'
import type { RunStatus } from '../api/types.ts'

const NAV_ITEMS = [
  { to: '/models', label: 'Model Library', icon: '🗂️' },
  { to: '/runs/new', label: 'New Run', icon: '⚡' },
]

export default function Layout() {
  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      {/* Sidebar */}
      <aside className="w-56 flex-shrink-0 bg-gray-900 text-white flex flex-col">
        {/* App header */}
        <div className="px-4 py-5 border-b border-gray-700">
          <div className="text-xs font-bold uppercase tracking-widest text-blue-400 mb-1">
            ART Platform
          </div>
          <div className="text-sm text-gray-300 leading-tight">
            Adversarial Robustness Testing
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-2 py-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(item => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                clsx(
                  'flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-blue-600 text-white'
                    : 'text-gray-300 hover:bg-gray-700 hover:text-white'
                )
              }
            >
              <span>{item.icon}</span>
              {item.label}
            </NavLink>
          ))}

          {/* Recent Runs section */}
          <RecentRunsList />
        </nav>

        {/* Footer */}
        <div className="px-4 py-3 border-t border-gray-700 text-xs text-gray-500">
          ART + Foolbox v1.0
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-6 py-6">
          <Outlet />
        </div>
      </main>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Recent Runs sidebar section (reads from localStorage for persistence)
// ---------------------------------------------------------------------------

function RecentRunsList() {
  const navigate = useNavigate()
  const recentIds: string[] = JSON.parse(localStorage.getItem('recentRuns') ?? '[]')

  if (recentIds.length === 0) return null

  return (
    <div className="pt-4">
      <div className="px-3 mb-1 text-xs uppercase tracking-wider text-gray-500 font-semibold">
        Recent Runs
      </div>
      {recentIds.slice(0, 5).map(id => (
        <RecentRunItem key={id} runId={id} onNavigate={() => navigate(`/runs/${id}`)} />
      ))}
    </div>
  )
}

function RecentRunItem({ runId, onNavigate }: { runId: string; onNavigate: () => void }) {
  const { data } = useQuery<RunStatus>({
    queryKey: ['run', runId],
    queryFn: () => getRun(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status === 'running' || status === 'queued' ? 5000 : false
    },
  })

  const statusColor: Record<string, string> = {
    queued: 'bg-yellow-400',
    running: 'bg-blue-400 animate-pulse',
    completed: 'bg-green-400',
    failed: 'bg-red-400',
    cancelled: 'bg-gray-400',
  }

  return (
    <button
      onClick={onNavigate}
      className="w-full flex items-center gap-2 px-3 py-2 rounded-md text-xs text-gray-300 hover:bg-gray-700 hover:text-white transition-colors text-left"
    >
      <span
        className={clsx(
          'w-2 h-2 rounded-full flex-shrink-0',
          statusColor[data?.status ?? 'queued'] ?? 'bg-gray-400'
        )}
      />
      <span className="truncate font-mono">{runId.slice(0, 8)}&hellip;</span>
      {data && <span className="ml-auto text-gray-500">{data.engine}</span>}
    </button>
  )
}
