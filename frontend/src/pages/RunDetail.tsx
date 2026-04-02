import { useCallback } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { getRun, cancelRun, getRunResults } from '../api/client.ts'
import RunProgressStream from '../components/RunProgressStream.tsx'
import type { ResultSummary, RunStatus } from '../api/types.ts'

const STATUS_COLORS: Record<string, string> = {
  queued: 'bg-yellow-100 text-yellow-800',
  running: 'bg-blue-100 text-blue-800',
  completed: 'bg-green-100 text-green-800',
  failed: 'bg-red-100 text-red-800',
  cancelled: 'bg-gray-100 text-gray-800',
}

export default function RunDetail() {
  const { runId } = useParams<{ runId: string }>()
  const qc = useQueryClient()

  const { data: run, isLoading } = useQuery<RunStatus>({
    queryKey: ['run', runId],
    queryFn: () => getRun(runId!),
    enabled: !!runId,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status === 'running' || status === 'queued' ? 3000 : false
    },
  })

  const { data: results } = useQuery<ResultSummary[]>({
    queryKey: ['results', runId],
    queryFn: () => getRunResults(runId!),
    enabled: run?.status === 'completed',
  })

  const cancelMut = useMutation({
    mutationFn: () => cancelRun(runId!),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['run', runId] }),
  })

  const handleProgress = useCallback(() => {
    // refresh run status on each progress event
    qc.invalidateQueries({ queryKey: ['run', runId] })
  }, [qc, runId])

  const handleCompleted = useCallback(
    (status: 'completed' | 'failed') => {
      qc.invalidateQueries({ queryKey: ['run', runId] })
      if (status === 'completed') {
        qc.invalidateQueries({ queryKey: ['results', runId] })
      }
    },
    [qc, runId]
  )

  if (!runId) return <div className="text-red-600">No run ID</div>

  if (isLoading) {
    return <div className="text-sm text-gray-500 text-center py-12">Loading run…</div>
  }

  if (!run) {
    return <div className="text-sm text-red-600 text-center py-12">Run not found.</div>
  }

  const attackIds: string[] = run.attack_configs
    ?.map((a: Record<string, unknown>) => a.attack_id as string) ?? []

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <div className="text-xs text-gray-500 mb-1">Run</div>
          <h1 className="text-xl font-bold text-gray-900 font-mono">{run.id}</h1>
        </div>
        <div className="flex items-center gap-3">
          <span
            className={clsx(
              'px-3 py-1 rounded-full text-sm font-semibold',
              STATUS_COLORS[run.status] ?? 'bg-gray-100 text-gray-700'
            )}
          >
            {run.status}
          </span>
          {(run.status === 'queued' || run.status === 'running') && (
            <button
              onClick={() => cancelMut.mutate()}
              disabled={cancelMut.isPending}
              className="px-3 py-1.5 text-sm font-medium text-red-600 border border-red-200 rounded-md hover:bg-red-50 disabled:opacity-50"
            >
              {cancelMut.isPending ? 'Cancelling…' : 'Cancel Run'}
            </button>
          )}
        </div>
      </div>

      {/* Meta info */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Engine', value: run.engine.toUpperCase() },
          { label: 'Progress', value: `${run.progress}%` },
          { label: 'Model ID', value: run.model_id.slice(0, 8) + '…' },
          { label: 'Sample ID', value: run.sample_id.slice(0, 8) + '…' },
        ].map(({ label, value }) => (
          <div key={label} className="bg-white border rounded-lg p-3 shadow-sm">
            <div className="text-xs text-gray-500">{label}</div>
            <div className="font-mono text-sm font-medium text-gray-900 mt-0.5">{value}</div>
          </div>
        ))}
      </div>

      {/* Progress bar */}
      <div>
        <div className="flex justify-between text-xs text-gray-500 mb-1">
          <span>Progress</span>
          <span>{run.progress}%</span>
        </div>
        <div className="w-full bg-gray-200 rounded-full h-2">
          <div
            className={clsx(
              'h-2 rounded-full transition-all',
              run.status === 'failed' ? 'bg-red-500' : 'bg-blue-600'
            )}
            style={{ width: `${run.progress}%` }}
          />
        </div>
        {run.current_attack && (
          <div className="text-xs text-gray-500 mt-1">Current: {run.current_attack}</div>
        )}
      </div>

      {/* Attack timeline */}
      {attackIds.length > 0 && (
        <div className="bg-white border rounded-xl p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Attack Timeline</h3>
          <div className="space-y-2">
            {attackIds.map((id, i) => {
              const isDone = run.status === 'completed'
              const isCurrent = run.current_attack === id
              return (
                <div key={id} className="flex items-center gap-3">
                  <div
                    className={clsx(
                      'w-6 h-6 rounded-full flex items-center justify-center text-xs flex-shrink-0',
                      isDone ? 'bg-green-500 text-white' : isCurrent ? 'bg-blue-500 text-white animate-pulse' : 'bg-gray-200 text-gray-500'
                    )}
                  >
                    {isDone ? '✓' : i + 1}
                  </div>
                  <div className={clsx('text-sm', isCurrent ? 'font-semibold text-blue-700' : 'text-gray-700')}>
                    {id}
                  </div>
                  {isCurrent && <span className="text-xs text-blue-500 animate-pulse">Running…</span>}
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* SSE stream (only while active) */}
      {(run.status === 'queued' || run.status === 'running') && (
        <div className="bg-white border rounded-xl p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Live Events</h3>
          <RunProgressStream
            runId={run.id}
            onProgress={handleProgress}
            onCompleted={handleCompleted}
          />
        </div>
      )}

      {/* Error */}
      {run.status === 'failed' && run.error_message && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-5 text-sm text-red-700">
          <div className="font-semibold mb-1">Run failed</div>
          <pre className="whitespace-pre-wrap font-mono text-xs">{run.error_message}</pre>
        </div>
      )}

      {/* Results summary */}
      {run.status === 'completed' && results && results.length > 0 && (
        <div className="bg-white border rounded-xl p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Results</h3>
          <div className="space-y-2">
            {results.map(r => (
              <div
                key={r.id}
                className="flex items-center justify-between border rounded-lg px-4 py-2.5"
              >
                <div className="flex items-center gap-3">
                  <span
                    className={clsx(
                      'w-2 h-2 rounded-full',
                      r.success ? 'bg-red-500' : 'bg-green-500'
                    )}
                  />
                  <span className="font-mono text-sm font-medium">{r.attack_id}</span>
                  {r.epsilon !== undefined && (
                    <span className="text-xs text-gray-400">ε={r.epsilon.toFixed(4)}</span>
                  )}
                  <span className={clsx('text-xs', r.success ? 'text-red-600' : 'text-green-600')}>
                    {r.success ? 'Fooled' : 'Robust'}
                  </span>
                </div>
                <div className="flex items-center gap-3 text-xs text-gray-500">
                  <span>L2: {r.norm_l2?.toFixed(4) ?? '—'}</span>
                  <span>L∞: {r.norm_linf?.toFixed(4) ?? '—'}</span>
                  <Link
                    to={`/results/${r.id}`}
                    className="text-blue-600 hover:underline font-medium"
                  >
                    Explore →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Timestamps */}
      <div className="text-xs text-gray-400 space-y-0.5">
        <div>Created: {new Date(run.created_at).toLocaleString()}</div>
        {run.started_at && <div>Started: {new Date(run.started_at).toLocaleString()}</div>}
        {run.finished_at && <div>Finished: {new Date(run.finished_at).toLocaleString()}</div>}
      </div>
    </div>
  )
}
