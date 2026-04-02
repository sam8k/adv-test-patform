import { useEffect, useRef, useState, useCallback } from 'react'
import { streamRunEvents } from '../api/client.ts'
import type { SSEAttackProgress, SSERunCompleted, SSERunStarted } from '../api/types.ts'

export interface ProgressEvent {
  ts: string
  event: string
  attackId?: string
  attackIndex?: number
  totalAttacks?: number
  epsilon?: number
  message: string
}

interface RunProgressStreamProps {
  runId: string
  onProgress?: (event: ProgressEvent) => void
  onCompleted?: (status: 'completed' | 'failed', message: string) => void
}

export default function RunProgressStream({
  runId,
  onProgress,
  onCompleted,
}: RunProgressStreamProps) {
  const [events, setEvents] = useState<ProgressEvent[]>([])
  const [connected, setConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const logRef = useRef<HTMLDivElement>(null)
  const cleanupRef = useRef<(() => void) | null>(null)

  const addEvent = useCallback((evt: ProgressEvent) => {
    setEvents(prev => [...prev.slice(-199), evt]) // keep last 200
    onProgress?.(evt)
  }, [onProgress])

  useEffect(() => {
    if (cleanupRef.current) cleanupRef.current()

    setEvents([])
    setConnected(false)
    setError(null)

    const cleanup = streamRunEvents(runId, {
      onOpen: () => setConnected(true),
      onError: () => {
        setConnected(false)
        setError('Connection lost. Attempting to reconnect…')
      },
      onEvent: (eventType, data) => {
        setConnected(true)
        setError(null)
        const ts = new Date().toISOString()

        if (eventType === 'run.started') {
          const d = data as SSERunStarted
          addEvent({ ts, event: 'run.started', totalAttacks: d.total_attacks, message: `Run started (${d.total_attacks} attacks)` })
        } else if (eventType === 'attack.progress') {
          const d = data as SSEAttackProgress
          addEvent({
            ts,
            event: 'attack.progress',
            attackId: d.attack_id,
            attackIndex: d.attack_index,
            totalAttacks: d.total_attacks,
            epsilon: d.epsilon,
            message: d.message || `${d.attack_id} [${d.attack_index}/${d.total_attacks}]${d.epsilon !== undefined ? ` eps=${d.epsilon.toFixed(4)}` : ''}`,
          })
        } else if (eventType === 'run.completed' || eventType === 'run.failed') {
          const d = data as SSERunCompleted
          addEvent({ ts, event: eventType, message: d.message || eventType })
          onCompleted?.(d.status, d.message)
        }
      },
    })

    cleanupRef.current = cleanup
    return cleanup
  }, [runId, addEvent, onCompleted])

  // Auto-scroll log to bottom
  useEffect(() => {
    const el = logRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [events])

  return (
    <div className="space-y-2">
      {/* Status bar */}
      <div className="flex items-center gap-2 text-xs">
        <span
          className={`w-2 h-2 rounded-full ${connected ? 'bg-green-400' : 'bg-red-400'} ${connected ? 'animate-pulse' : ''}`}
        />
        <span className="text-gray-500">{connected ? 'Live' : 'Disconnected'}</span>
        {error && <span className="text-amber-600">{error}</span>}
        <span className="ml-auto text-gray-400">{events.length} events</span>
      </div>

      {/* Event log */}
      <div ref={logRef} className="event-log">
        {events.length === 0 && (
          <span className="text-gray-500">Waiting for events…</span>
        )}
        {events.map((evt, i) => (
          <div key={i} className="mb-0.5">
            <span className="text-gray-500">{evt.ts.split('T')[1]?.slice(0, 8)} </span>
            <span className={eventColor(evt.event)}>[{evt.event}] </span>
            <span>{evt.message}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function eventColor(event: string): string {
  if (event === 'run.completed') return 'text-green-400'
  if (event === 'run.failed') return 'text-red-400'
  if (event === 'run.started') return 'text-blue-400'
  return 'text-yellow-400'
}
