import { useMemo } from 'react'
import {
  LineChart, Line, XAxis, YAxis, Tooltip as RechartsTooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts'
import { FieldLabel } from './Tooltip.tsx'
import type { EpsilonGrid, EpsilonMode } from '../api/types.ts'

interface EpsilonGridBuilderProps {
  value: EpsilonGrid
  onChange: (grid: EpsilonGrid) => void
}

function linspace(min: number, max: number, steps: number): number[] {
  if (steps <= 1) return [min]
  return Array.from({ length: steps }, (_, i) => min + (i * (max - min)) / (steps - 1))
}

function resolveGrid(grid: EpsilonGrid): number[] {
  switch (grid.mode) {
    case 'single':
      return [grid.value ?? 0.03]
    case 'linspace':
      return linspace(grid.min ?? 0.01, grid.max ?? 0.3, grid.steps ?? 10)
    case 'custom':
      return (grid.values ?? []).slice().sort((a, b) => a - b)
    default:
      return []
  }
}

export default function EpsilonGridBuilder({ value, onChange }: EpsilonGridBuilderProps) {
  const resolved = useMemo(() => resolveGrid(value), [value])
  const chartData = resolved.map((eps, i) => ({ index: i + 1, eps }))

  const setMode = (mode: EpsilonMode) => onChange({ ...value, mode })
  const set = <K extends keyof EpsilonGrid>(k: K, v: EpsilonGrid[K]) =>
    onChange({ ...value, [k]: v })

  return (
    <div className="space-y-4">
      {/* Mode selector */}
      <div>
        <FieldLabel label="Epsilon Mode" tooltip="Epsilon controls the maximum allowed perturbation. Single = test one value. Linear Grid = sweep across a range to produce a robust accuracy curve. Custom = specify exact values to test." />
        <div className="flex gap-3">
          {(['single', 'linspace', 'custom'] as EpsilonMode[]).map(m => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={`px-3 py-1.5 text-sm rounded-md border font-medium transition-colors ${
                value.mode === m
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-gray-700 border-gray-300 hover:border-gray-400'
              }`}
            >
              {m === 'single' ? 'Single' : m === 'linspace' ? 'Linear Grid' : 'Custom List'}
            </button>
          ))}
        </div>
      </div>

      {/* Mode-specific inputs */}
      {value.mode === 'single' && (
        <div>
          <label className="block text-sm text-gray-700 mb-1">Epsilon value</label>
          <input
            type="number"
            step="0.001"
            min={0}
            max={1}
            value={value.value ?? 0.03}
            onChange={e => set('value', Number(e.target.value))}
            className="w-32 border border-gray-300 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      )}

      {value.mode === 'linspace' && (
        <div className="grid grid-cols-3 gap-3">
          {(
            [
              { key: 'min', label: 'Min', def: 0.01 },
              { key: 'max', label: 'Max', def: 0.3 },
              { key: 'steps', label: 'Steps', def: 10 },
            ] as const
          ).map(({ key, label, def }) => (
            <div key={key}>
              <label className="block text-xs text-gray-600 mb-1">{label}</label>
              <input
                type="number"
                step={key === 'steps' ? 1 : 0.01}
                min={key === 'steps' ? 2 : 0}
                value={(value as unknown as Record<string, number>)[key] ?? def}
                onChange={e =>
                  set(key as keyof EpsilonGrid, key === 'steps' ? Math.round(Number(e.target.value)) : Number(e.target.value))
                }
                className="w-full border border-gray-300 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          ))}
        </div>
      )}

      {value.mode === 'custom' && (
        <div>
          <label className="block text-sm text-gray-700 mb-1">
            Epsilon values (comma-separated)
          </label>
          <input
            type="text"
            placeholder="0.01, 0.05, 0.1, 0.2, 0.3"
            value={(value.values ?? []).join(', ')}
            onChange={e => {
              const vals = e.target.value
                .split(',')
                .map(s => Number(s.trim()))
                .filter(n => !isNaN(n) && n >= 0)
              set('values', vals)
            }}
            className="w-full border border-gray-300 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      )}

      {/* Preview chart */}
      {resolved.length > 1 && (
        <div>
          <div className="text-xs text-gray-500 mb-1">
            Preview: {resolved.length} epsilon value(s) from{' '}
            {resolved[0].toFixed(4)} to {resolved[resolved.length - 1].toFixed(4)}
          </div>
          <ResponsiveContainer width="100%" height={100}>
            <LineChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="index" tick={{ fontSize: 10 }} label={{ value: 'step', position: 'insideBottomRight', offset: -5, fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} width={45} />
              <RechartsTooltip formatter={(v: number) => v.toFixed(5)} labelFormatter={i => `Step ${i}`} />
              <Line type="monotone" dataKey="eps" stroke="#2563eb" dot={resolved.length < 30} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {resolved.length === 1 && (
        <div className="text-xs text-gray-500">
          Single epsilon: <span className="font-mono font-medium">{resolved[0]?.toFixed(5)}</span>
        </div>
      )}
    </div>
  )
}
