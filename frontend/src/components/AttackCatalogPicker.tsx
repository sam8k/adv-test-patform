import { clsx } from 'clsx'
import type { AttackCatalogItem, EngineType } from '../api/types.ts'

interface AttackCatalogPickerProps {
  attacks: AttackCatalogItem[]
  selected: Set<string>
  engine: EngineType
  onToggle: (attackId: string) => void
}

const CATEGORY_ORDER = ['gradient', 'score', 'decision', 'universal'] as const
const CATEGORY_LABELS: Record<string, string> = {
  gradient: 'Gradient-Based (White-Box)',
  score: 'Score-Based (Black-Box)',
  decision: 'Decision-Based (Black-Box)',
  universal: 'Universal Perturbations',
}

const THREAT_BADGE: Record<string, string> = {
  whitebox: 'bg-red-100 text-red-700',
  blackbox: 'bg-yellow-100 text-yellow-700',
  agnostic: 'bg-purple-100 text-purple-700',
}

export default function AttackCatalogPicker({
  attacks,
  selected,
  engine,
  onToggle,
}: AttackCatalogPickerProps) {
  const grouped = CATEGORY_ORDER.reduce<Record<string, AttackCatalogItem[]>>((acc, cat) => {
    acc[cat] = attacks.filter(a => a.category === cat)
    return acc
  }, {} as Record<string, AttackCatalogItem[]>)

  return (
    <div className="space-y-6">
      {CATEGORY_ORDER.map(cat => {
        const items = grouped[cat]
        if (!items.length) return null
        return (
          <div key={cat}>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-2">
              {CATEGORY_LABELS[cat]}
            </h4>
            <div className="space-y-2">
              {items.map(attack => {
                const supported = attack.supported_engines.includes(engine)
                const isSelected = selected.has(attack.id)

                return (
                  <button
                    key={attack.id}
                    type="button"
                    disabled={!supported}
                    onClick={() => supported && onToggle(attack.id)}
                    className={clsx(
                      'w-full text-left px-4 py-3 rounded-lg border-2 transition-all',
                      isSelected && supported
                        ? 'border-blue-500 bg-blue-50'
                        : supported
                        ? 'border-gray-200 hover:border-gray-300 bg-white'
                        : 'border-gray-100 bg-gray-50 opacity-50 cursor-not-allowed'
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-3">
                        {/* Checkbox indicator */}
                        <div
                          className={clsx(
                            'w-4 h-4 rounded border flex items-center justify-center flex-shrink-0',
                            isSelected && supported
                              ? 'bg-blue-600 border-blue-600'
                              : 'border-gray-300'
                          )}
                        >
                          {isSelected && supported && (
                            <svg className="w-3 h-3 text-white" viewBox="0 0 12 12" fill="currentColor">
                              <path d="M10 3L5 8.5 2 5.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" fill="none" />
                            </svg>
                          )}
                        </div>
                        <div>
                          <div className="font-medium text-sm text-gray-900">{attack.display_name}</div>
                          <div className="text-xs text-gray-500 mt-0.5 line-clamp-1">{attack.description}</div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        <span
                          className={clsx(
                            'text-xs px-2 py-0.5 rounded-full font-medium',
                            THREAT_BADGE[attack.threat_model]
                          )}
                        >
                          {attack.threat_model}
                        </span>
                        {!supported && (
                          <span className="text-xs text-gray-400">
                            {engine} unsupported
                          </span>
                        )}
                      </div>
                    </div>
                  </button>
                )
              })}
            </div>
          </div>
        )
      })}
    </div>
  )
}
