import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { getResult, getArtifacts } from '../api/client.ts'
import ResultDashboard from '../components/ResultDashboard.tsx'
import ImageCompareViewer from '../components/ImageCompareViewer.tsx'
import type { ArtifactRef, ResultSummary } from '../api/types.ts'

export default function ResultExplorer() {
  const { resultId } = useParams<{ resultId: string }>()

  const { data: resultSummary, isLoading: resultLoading, error: resultError } = useQuery<ResultSummary>({
    queryKey: ['result', resultId],
    queryFn: () => getResult(resultId!),
    enabled: !!resultId,
  })

  const { data: artifacts, isLoading: artLoading } = useQuery<ArtifactRef>({
    queryKey: ['artifacts', resultId],
    queryFn: () => getArtifacts(resultId!),
    enabled: !!resultId,
  })

  const [activeTab, setActiveTab] = useState<'assessment' | 'dashboard' | 'images'>('assessment')

  if (!resultId) return <div className="text-red-600">No result ID</div>

  if (resultLoading || artLoading) {
    return <div className="text-sm text-gray-500 text-center py-12">Loading result...</div>
  }

  if (resultError || !resultSummary) {
    return (
      <div className="text-center py-12 space-y-3">
        <div className="text-red-600 text-sm">Failed to load result. {String(resultError ?? '')}</div>
        <Link to="/" className="text-blue-600 underline text-sm">Back to home</Link>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <div className="text-xs text-gray-500 mb-1">Result</div>
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-bold text-gray-900 font-mono">{resultId}</h1>
          <div className="flex items-center gap-3">
            <Link
              to={`/runs/${resultSummary.run_id}`}
              className="text-sm text-blue-600 hover:underline"
            >
              &larr; Back to Run
            </Link>
            <ExportButton resultId={resultId} artifacts={artifacts} result={resultSummary} />
          </div>
        </div>
      </div>

      {/* Summary bar */}
      <div className="flex items-center gap-4 text-sm bg-white border rounded-xl px-5 py-3 shadow-sm flex-wrap">
        <div>
          Attack:{' '}
          <span className="font-mono font-semibold text-gray-900">{resultSummary.attack_id}</span>
        </div>
        {resultSummary.epsilon !== undefined && resultSummary.epsilon !== null && (
          <div>
            &epsilon;: <span className="font-mono">{resultSummary.epsilon.toFixed(5)}</span>
          </div>
        )}
        <div>
          Outcome:{' '}
          <span className={resultSummary.success ? 'text-red-600 font-semibold' : 'text-green-600 font-semibold'}>
            {resultSummary.success ? 'VULNERABLE - Attack succeeded' : 'ROBUST - Attack failed'}
          </span>
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b border-gray-200">
        <nav className="flex gap-0 -mb-px">
          {([
            { id: 'assessment' as const, label: 'Vulnerability Assessment' },
            { id: 'dashboard' as const, label: 'Metrics & Curves' },
            { id: 'images' as const, label: 'Image Comparison' },
          ]).map(tab => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`px-5 py-2.5 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab.id
                  ? 'border-blue-600 text-blue-700'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      {/* Tab content */}
      <div className="bg-white border rounded-xl p-6 shadow-sm">
        {activeTab === 'assessment' && (
          <VulnerabilityAssessment result={resultSummary} />
        )}
        {activeTab === 'dashboard' && (
          <ResultDashboard result={resultSummary} />
        )}
        {activeTab === 'images' && artifacts && (
          <ImageCompareViewer artifacts={artifacts} result={resultSummary} />
        )}
        {activeTab === 'images' && !artifacts && (
          <div className="text-sm text-gray-500 text-center py-8">
            No artifacts available for this result.
          </div>
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Vulnerability Assessment Panel
// ---------------------------------------------------------------------------

function VulnerabilityAssessment({ result }: { result: ResultSummary }) {
  const hasMetrics = result.norm_l2 !== undefined && result.norm_l2 !== null
  const hasRobustCurve = result.robust_accuracy_curve && result.robust_accuracy_curve.length > 1
  const hasPredictions = result.clean_label !== undefined && result.clean_label !== null

  // Determine severity
  const getSeverity = (): { level: string; color: string; bgColor: string; borderColor: string; description: string } => {
    if (!result.success && !hasRobustCurve) {
      return {
        level: 'ROBUST',
        color: 'text-green-800',
        bgColor: 'bg-green-50',
        borderColor: 'border-green-300',
        description: 'The model correctly classified the input even after the adversarial attack. The model appears robust against this specific attack configuration.',
      }
    }
    if (!result.success && hasRobustCurve) {
      const minRA = Math.min(...result.robust_accuracy_curve!.map(p => p.robust_accuracy))
      if (minRA > 0.5) {
        return {
          level: 'LOW RISK',
          color: 'text-blue-800',
          bgColor: 'bg-blue-50',
          borderColor: 'border-blue-300',
          description: `The model maintained >${(minRA * 100).toFixed(0)}% accuracy across all tested epsilon values. Robustness is acceptable for this attack type, but further testing with stronger attacks is recommended.`,
        }
      }
      return {
        level: 'MEDIUM RISK',
        color: 'text-yellow-800',
        bgColor: 'bg-yellow-50',
        borderColor: 'border-yellow-300',
        description: `The model's accuracy dropped to ${(minRA * 100).toFixed(0)}% at higher epsilon values. While it wasn't fully fooled at the tested epsilon, increasing the perturbation budget may succeed.`,
      }
    }
    if (result.success && hasMetrics && result.norm_linf !== undefined) {
      if (result.norm_linf < 0.01) {
        return {
          level: 'CRITICAL',
          color: 'text-red-900',
          bgColor: 'bg-red-100',
          borderColor: 'border-red-400',
          description: `The model was fooled with an imperceptible perturbation (L-inf=${result.norm_linf.toFixed(5)}). This means an attacker can change the model's prediction with changes invisible to the human eye. Immediate remediation is needed.`,
        }
      }
      if (result.norm_linf < 0.05) {
        return {
          level: 'HIGH',
          color: 'text-red-800',
          bgColor: 'bg-red-50',
          borderColor: 'border-red-300',
          description: `The attack succeeded with a small perturbation (L-inf=${result.norm_linf.toFixed(5)}). The adversarial example would be difficult for a human to distinguish from the original. The model is vulnerable to this attack.`,
        }
      }
      return {
        level: 'MEDIUM',
        color: 'text-orange-800',
        bgColor: 'bg-orange-50',
        borderColor: 'border-orange-300',
        description: `The attack succeeded but required a larger perturbation (L-inf=${result.norm_linf.toFixed(5)}). The changes may be noticeable to a careful observer, but the model is still vulnerable.`,
      }
    }
    if (result.success) {
      return {
        level: 'HIGH',
        color: 'text-red-800',
        bgColor: 'bg-red-50',
        borderColor: 'border-red-300',
        description: 'The attack successfully changed the model\'s prediction. The model is vulnerable to this adversarial attack.',
      }
    }
    return {
      level: 'UNKNOWN',
      color: 'text-gray-800',
      bgColor: 'bg-gray-50',
      borderColor: 'border-gray-300',
      description: 'Insufficient data to assess vulnerability. The attack may not have produced measurable results.',
    }
  }

  const severity = getSeverity()

  const findings: { icon: string; title: string; detail: string; type: 'danger' | 'warning' | 'success' | 'info' }[] = []

  // Build findings
  if (result.success) {
    findings.push({
      icon: 'X',
      title: 'Model prediction was changed by the attack',
      detail: hasPredictions
        ? `Original prediction: Class ${result.clean_label}${result.clean_confidence ? ` (${(result.clean_confidence * 100).toFixed(1)}% confidence)` : ''} -> Adversarial prediction: Class ${result.adv_label}${result.adv_confidence ? ` (${(result.adv_confidence * 100).toFixed(1)}% confidence)` : ''}`
        : 'The adversarial example caused a misclassification.',
      type: 'danger',
    })
  } else {
    findings.push({
      icon: '\u2713',
      title: 'Model prediction remained correct under attack',
      detail: hasPredictions
        ? `Model consistently predicted Class ${result.clean_label}${result.clean_confidence ? ` with ${(result.clean_confidence * 100).toFixed(1)}% confidence` : ''}.`
        : 'The model was not fooled by this attack configuration.',
      type: 'success',
    })
  }

  if (hasMetrics) {
    const imperceptible = (result.norm_linf ?? 1) < 0.03
    findings.push({
      icon: imperceptible ? '!' : 'i',
      title: `Perturbation magnitude: L2=${result.norm_l2?.toFixed(5) ?? 'N/A'}, L-inf=${result.norm_linf?.toFixed(5) ?? 'N/A'}`,
      detail: imperceptible
        ? 'The perturbation is below the human perception threshold (L-inf < 0.03). An adversary could apply this attack without detection.'
        : 'The perturbation is within detectable range. Visual inspection or input validation may catch adversarial inputs.',
      type: imperceptible && result.success ? 'danger' : 'info',
    })
    findings.push({
      icon: 'i',
      title: `Modified ${result.norm_l0?.toFixed(0) ?? 'N/A'} pixels (L0 norm)`,
      detail: 'L0 measures the number of pixels changed. Lower L0 means the attack is more targeted and harder to detect.',
      type: 'info',
    })
  }

  if (hasRobustCurve) {
    const curve = result.robust_accuracy_curve!
    const maxEps = curve[curve.length - 1].epsilon
    const minRA = Math.min(...curve.map(p => p.robust_accuracy))
    const breakpointIdx = curve.findIndex(p => p.robust_accuracy < 1.0)
    const breakEps = breakpointIdx >= 0 ? curve[breakpointIdx].epsilon : null

    findings.push({
      icon: breakEps ? '!' : '\u2713',
      title: breakEps
        ? `Robustness breaks at epsilon=${breakEps.toFixed(4)}`
        : `Model remains robust across all tested epsilons (up to ${maxEps.toFixed(4)})`,
      detail: breakEps
        ? `Accuracy drops below 100% at epsilon=${breakEps.toFixed(4)}. Minimum accuracy: ${(minRA * 100).toFixed(0)}% at epsilon=${maxEps.toFixed(4)}.`
        : 'The model maintained correct predictions for all perturbation budgets tested. Consider testing with larger epsilons.',
      type: breakEps ? 'warning' : 'success',
    })
  }

  if (result.attack_params) {
    const params = result.attack_params
    findings.push({
      icon: 'i',
      title: 'Attack configuration',
      detail: Object.entries(params).map(([k, v]) => `${k}=${v}`).join(', '),
      type: 'info',
    })
  }

  // Recommendations
  const recommendations: string[] = []
  if (result.success) {
    recommendations.push('Apply adversarial training: retrain the model with adversarial examples generated by this attack.')
    recommendations.push('Implement input preprocessing defenses (e.g., JPEG compression, spatial smoothing, feature squeezing).')
    recommendations.push('Consider using a certified defense or randomized smoothing for provable robustness guarantees.')
    recommendations.push('Test with additional attack types (decision-based, score-based) to understand the full threat surface.')
  } else {
    recommendations.push('Test with stronger attacks (C&W, AutoAttack) and larger epsilon values to confirm robustness.')
    recommendations.push('Evaluate across multiple attack types to ensure robustness is not limited to a single attack method.')
    recommendations.push('Consider adversarial training as a proactive defense even if current attacks fail.')
  }

  const findingColors = {
    danger: { bg: 'bg-red-50', border: 'border-red-200', icon: 'bg-red-500', text: 'text-red-800' },
    warning: { bg: 'bg-yellow-50', border: 'border-yellow-200', icon: 'bg-yellow-500', text: 'text-yellow-800' },
    success: { bg: 'bg-green-50', border: 'border-green-200', icon: 'bg-green-500', text: 'text-green-800' },
    info: { bg: 'bg-blue-50', border: 'border-blue-200', icon: 'bg-blue-500', text: 'text-blue-800' },
  }

  return (
    <div className="space-y-6">
      {/* Severity banner */}
      <div className={clsx('rounded-xl border-2 p-6', severity.bgColor, severity.borderColor)}>
        <div className="flex items-start gap-4">
          <div className={clsx(
            'flex-shrink-0 w-12 h-12 rounded-full flex items-center justify-center text-white font-bold text-lg',
            result.success ? 'bg-red-600' : 'bg-green-600'
          )}>
            {result.success ? '!' : '\u2713'}
          </div>
          <div>
            <div className="flex items-center gap-3 mb-1">
              <h3 className={clsx('text-xl font-bold', severity.color)}>
                {severity.level}
              </h3>
              <span className={clsx(
                'px-3 py-1 rounded-full text-xs font-bold uppercase',
                result.success ? 'bg-red-600 text-white' : 'bg-green-600 text-white'
              )}>
                {result.success ? 'Vulnerable' : 'Not Vulnerable'}
              </span>
            </div>
            <p className={clsx('text-sm leading-relaxed', severity.color)}>{severity.description}</p>
          </div>
        </div>
      </div>

      {/* Attack details grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <DetailCard label="Attack Method" value={result.attack_id.toUpperCase()} />
        <DetailCard label="Epsilon" value={result.epsilon?.toFixed(5) ?? 'N/A'} />
        <DetailCard label="Clean Prediction" value={result.clean_label !== undefined && result.clean_label !== null ? `Class ${result.clean_label}` : 'N/A'} />
        <DetailCard label="Adversarial Prediction" value={result.adv_label !== undefined && result.adv_label !== null ? `Class ${result.adv_label}` : 'N/A'}
          highlight={result.success} />
      </div>

      {/* Findings */}
      <div>
        <h4 className="text-sm font-bold text-gray-800 uppercase tracking-wide mb-3">Findings</h4>
        <div className="space-y-3">
          {findings.map((f, i) => {
            const c = findingColors[f.type]
            return (
              <div key={i} className={clsx('rounded-lg border p-4 flex gap-3', c.bg, c.border)}>
                <div className={clsx('flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-white text-xs font-bold', c.icon)}>
                  {f.icon}
                </div>
                <div>
                  <div className={clsx('text-sm font-semibold', c.text)}>{f.title}</div>
                  <div className="text-xs text-gray-600 mt-0.5">{f.detail}</div>
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Perturbation norms table */}
      {hasMetrics && (
        <div>
          <h4 className="text-sm font-bold text-gray-800 uppercase tracking-wide mb-3">Perturbation Analysis</h4>
          <div className="overflow-hidden rounded-lg border">
            <table className="w-full text-sm">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase">Norm</th>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase">Value</th>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase">Interpretation</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                <tr><td className="px-4 py-2 font-mono font-medium">L0</td><td className="px-4 py-2 font-mono">{result.norm_l0?.toFixed(0) ?? 'N/A'}</td><td className="px-4 py-2 text-gray-600 text-xs">Number of pixels modified</td></tr>
                <tr><td className="px-4 py-2 font-mono font-medium">L1</td><td className="px-4 py-2 font-mono">{result.norm_l1?.toFixed(5) ?? 'N/A'}</td><td className="px-4 py-2 text-gray-600 text-xs">Sum of absolute changes (total perturbation)</td></tr>
                <tr><td className="px-4 py-2 font-mono font-medium">L2</td><td className="px-4 py-2 font-mono">{result.norm_l2?.toFixed(5) ?? 'N/A'}</td><td className="px-4 py-2 text-gray-600 text-xs">Euclidean distance (perceptual similarity)</td></tr>
                <tr><td className="px-4 py-2 font-mono font-medium">L-inf</td><td className="px-4 py-2 font-mono">{result.norm_linf?.toFixed(5) ?? 'N/A'}</td><td className="px-4 py-2 text-gray-600 text-xs">Maximum single-pixel change ({"<"}0.03 = imperceptible)</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Recommendations */}
      <div>
        <h4 className="text-sm font-bold text-gray-800 uppercase tracking-wide mb-3">Recommendations</h4>
        <div className="bg-gray-50 rounded-lg border p-4 space-y-2">
          {recommendations.map((rec, i) => (
            <div key={i} className="flex gap-2 text-sm text-gray-700">
              <span className="text-blue-500 flex-shrink-0">{i + 1}.</span>
              <span>{rec}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function DetailCard({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className={clsx('rounded-lg border p-3', highlight ? 'bg-red-50 border-red-200' : 'bg-white')}>
      <div className="text-xs text-gray-500 mb-0.5">{label}</div>
      <div className={clsx('font-mono text-sm font-bold', highlight ? 'text-red-700' : 'text-gray-900')}>{value}</div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Export button
// ---------------------------------------------------------------------------

function ExportButton({
  resultId,
  artifacts,
  result,
}: {
  resultId: string
  artifacts: ArtifactRef | undefined
  result: ResultSummary
}) {
  const handleExport = () => {
    const data = {
      result_id: resultId,
      ...result,
      artifacts: artifacts ? {
        original_url: artifacts.original_url,
        adversarial_url: artifacts.adversarial_url,
        heatmap_url: artifacts.heatmap_url,
      } : null,
      exported_at: new Date().toISOString(),
    }
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `result-${resultId.slice(0, 8)}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <button
      type="button"
      onClick={handleExport}
      className="px-3 py-1.5 text-xs font-medium border border-gray-300 rounded-md hover:bg-gray-50 text-gray-700"
    >
      Export JSON
    </button>
  )
}
