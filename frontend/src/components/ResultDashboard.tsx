import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine,
} from 'recharts'
import type { ResultSummary } from '../api/types.ts'

interface ResultDashboardProps {
  result: ResultSummary
  classLabels?: string[]
}

export default function ResultDashboard({ result, classLabels }: ResultDashboardProps) {
  const labelName = (idx?: number) =>
    idx !== undefined ? (classLabels?.[idx] ?? `Class ${idx}`) : '—'

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <MetricCard
          label="Attack Success"
          value={result.success ? 'Yes' : 'No'}
          color={result.success ? 'text-red-600' : 'text-green-600'}
        />
        <MetricCard
          label="Avg L2 Norm"
          value={result.norm_l2 !== undefined ? result.norm_l2.toFixed(4) : '—'}
          color="text-gray-900"
        />
        <MetricCard
          label="Avg L∞ Norm"
          value={result.norm_linf !== undefined ? result.norm_linf.toFixed(4) : '—'}
          color="text-gray-900"
        />
        <MetricCard
          label="Epsilon"
          value={result.epsilon !== undefined ? result.epsilon.toFixed(4) : '—'}
          color="text-gray-900"
        />
      </div>

      {/* Prediction comparison */}
      <div className="grid grid-cols-2 gap-4">
        <div className="bg-green-50 rounded-lg p-4 border border-green-200">
          <div className="text-xs text-green-700 uppercase font-semibold mb-1">Clean Prediction</div>
          <div className="text-lg font-bold text-green-900">{labelName(result.clean_label)}</div>
          {result.clean_confidence !== undefined && (
            <div className="text-sm text-green-700 mt-0.5">
              {(result.clean_confidence * 100).toFixed(1)}% confidence
            </div>
          )}
        </div>
        <div className={`rounded-lg p-4 border ${result.success ? 'bg-red-50 border-red-200' : 'bg-gray-50 border-gray-200'}`}>
          <div className={`text-xs uppercase font-semibold mb-1 ${result.success ? 'text-red-700' : 'text-gray-600'}`}>
            Adversarial Prediction
          </div>
          <div className={`text-lg font-bold ${result.success ? 'text-red-900' : 'text-gray-700'}`}>
            {labelName(result.adv_label)}
          </div>
          {result.adv_confidence !== undefined && (
            <div className={`text-sm mt-0.5 ${result.success ? 'text-red-700' : 'text-gray-600'}`}>
              {(result.adv_confidence * 100).toFixed(1)}% confidence
            </div>
          )}
        </div>
      </div>

      {/* Norm breakdown */}
      <div>
        <h4 className="text-sm font-semibold text-gray-700 mb-3">Perturbation Norms</h4>
        <div className="grid grid-cols-4 gap-3">
          {[
            { label: 'L0', value: result.norm_l0 },
            { label: 'L1', value: result.norm_l1 },
            { label: 'L2', value: result.norm_l2 },
            { label: 'L∞', value: result.norm_linf },
          ].map(({ label, value }) => (
            <div key={label} className="bg-gray-50 rounded-lg p-3 text-center border">
              <div className="text-xs text-gray-500 mb-1">{label}</div>
              <div className="font-mono text-sm font-medium text-gray-900">
                {value !== undefined ? value.toFixed(5) : '—'}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Robust accuracy curve */}
      {result.robust_accuracy_curve && result.robust_accuracy_curve.length > 1 && (
        <div>
          <h4 className="text-sm font-semibold text-gray-700 mb-3">
            Robust Accuracy vs. Epsilon
          </h4>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={result.robust_accuracy_curve} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis
                dataKey="epsilon"
                tickFormatter={(v: number) => v.toFixed(3)}
                label={{ value: 'ε', position: 'insideBottomRight', offset: -5 }}
                tick={{ fontSize: 11 }}
              />
              <YAxis
                domain={[0, 1]}
                tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
                tick={{ fontSize: 11 }}
                width={45}
              />
              <Tooltip
                formatter={(v: number) => [`${(v * 100).toFixed(1)}%`, 'Robust Acc.']}
                labelFormatter={(l: number) => `ε = ${l.toFixed(5)}`}
              />
              <ReferenceLine y={0.5} stroke="#ef4444" strokeDasharray="4 4" label={{ value: '50%', fontSize: 10 }} />
              <Line
                type="monotone"
                dataKey="robust_accuracy"
                stroke="#2563eb"
                strokeWidth={2}
                dot={result.robust_accuracy_curve.length < 30}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}

function MetricCard({
  label,
  value,
  color,
}: {
  label: string
  value: string
  color: string
}) {
  return (
    <div className="bg-white rounded-lg border p-4 shadow-sm">
      <div className="text-xs text-gray-500 mb-1">{label}</div>
      <div className={`text-xl font-bold ${color}`}>{value}</div>
    </div>
  )
}
