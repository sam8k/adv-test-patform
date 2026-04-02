import { useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation } from '@tanstack/react-query'
import { useDropzone } from 'react-dropzone'
import { clsx } from 'clsx'
import { getAttacks, uploadSample, createRun } from '../api/client.ts'
import AttackCatalogPicker from '../components/AttackCatalogPicker.tsx'
import AttackParamEditor from '../components/AttackParamEditor.tsx'
import EpsilonGridBuilder from '../components/EpsilonGridBuilder.tsx'
import type {
  AttackCatalogItem,
  AttackConfig,
  EngineType,
  EpsilonGrid,
  ModelMeta,
  SampleMeta,
} from '../api/types.ts'

type Step = 1 | 2 | 3 | 4

const STEP_LABELS = ['Select Model', 'Upload Image', 'Configure Attacks', 'Review & Run']

// ---------------------------------------------------------------------------
// Preset attack bundles
// ---------------------------------------------------------------------------

const PRESETS: { id: string; label: string; description: string; attacks: string[] }[] = [
  {
    id: 'baseline',
    label: 'Baseline',
    description: 'Quick sanity check: FGSM + PGD L∞',
    attacks: ['fgsm', 'pgd_linf'],
  },
  {
    id: 'blackbox',
    label: 'Black-Box Only',
    description: 'No gradient access: Square + Boundary',
    attacks: ['square', 'boundary'],
  },
  {
    id: 'strong',
    label: 'Strong Evaluation',
    description: 'Comprehensive suite: PGD + CW + AutoAttack + HopSkipJump',
    attacks: ['pgd_linf', 'pgd_l2', 'cw_l2', 'auto_attack', 'hopskipjump'],
  },
  {
    id: 'custom',
    label: 'Custom',
    description: 'Choose your own attacks manually.',
    attacks: [],
  },
]

export default function NewRun() {
  const navigate = useNavigate()
  const [step, setStep] = useState<Step>(1)

  // Step 1
  const [selectedModel, setSelectedModel] = useState<ModelMeta | null>(null)
  const [engine, setEngine] = useState<EngineType>('art')

  // Step 2
  const [sample, setSample] = useState<SampleMeta | null>(null)
  const [imageFile, setImageFile] = useState<File | null>(null)
  const [trueLabel, setTrueLabel] = useState<string>('')

  // Step 3
  const [selectedPreset, setSelectedPreset] = useState<string>('baseline')
  const [selectedAttacks, setSelectedAttacks] = useState<Set<string>>(
    new Set(['fgsm', 'pgd_linf'])
  )
  const [attackParams, setAttackParams] = useState<Record<string, Record<string, number | boolean | string>>>({})
  const [epsilonGrids, setEpsilonGrids] = useState<Record<string, EpsilonGrid>>({})

  // Errors
  const [error, setError] = useState<string | null>(null)

  const { data: allAttacks = [] } = useQuery<AttackCatalogItem[]>({
    queryKey: ['attacks'],
    queryFn: getAttacks,
  })

  const uploadSampleMut = useMutation({
    mutationFn: ({ file, label }: { file: File; label?: number }) =>
      uploadSample(file, { trueLabel: label }),
    onSuccess: s => setSample(s),
    onError: (e) => setError(String(e)),
  })

  const createRunMut = useMutation({
    mutationFn: () => {
      if (!selectedModel || !sample) throw new Error('Model and sample required')
      const attacks: AttackConfig[] = Array.from(selectedAttacks).map(id => ({
        attack_id: id,
        params: attackParams[id] ?? {},
        epsilon_grid: epsilonGrids[id],
      }))
      return createRun({
        model_id: selectedModel.id,
        sample_id: sample.id,
        engine,
        attacks,
      })
    },
    onSuccess: run => {
      const stored: string[] = JSON.parse(localStorage.getItem('recentRuns') ?? '[]')
      localStorage.setItem('recentRuns', JSON.stringify([run.id, ...stored].slice(0, 20)))
      navigate(`/runs/${run.id}`)
    },
    onError: (e) => setError(String(e)),
  })



  const applyPreset = (presetId: string) => {
    setSelectedPreset(presetId)
    const preset = PRESETS.find(p => p.id === presetId)
    if (preset && preset.attacks.length > 0) {
      setSelectedAttacks(new Set(preset.attacks))
    }
  }

  const toggleAttack = (id: string) => {
    setSelectedAttacks(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const onDrop = useCallback((accepted: File[]) => {
    if (accepted[0]) setImageFile(accepted[0])
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    multiple: false,
    accept: { 'image/*': ['.png', '.jpg', '.jpeg', '.webp', '.bmp'] },
  })

  const canAdvance = (): boolean => {
    if (step === 1) return selectedModel !== null
    if (step === 2) return sample !== null || imageFile !== null
    if (step === 3) return selectedAttacks.size > 0
    return true
  }

  const handleNext = async () => {
    setError(null)
    if (step === 2 && imageFile && !sample) {
      const label = trueLabel.trim() ? Number(trueLabel) : undefined
      await uploadSampleMut.mutateAsync({ file: imageFile, label })
    }
    if (step === 4) {
      createRunMut.mutate()
      return
    }
    setStep(s => (s < 4 ? ((s + 1) as Step) : s))
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">New Adversarial Run</h1>
        <p className="text-sm text-gray-500 mt-1">
          Configure and launch an adversarial evaluation in {STEP_LABELS.length} steps.
        </p>
      </div>

      {/* Step indicator */}
      <div className="flex items-center gap-0">
        {STEP_LABELS.map((label, i) => {
          const s = (i + 1) as Step
          const active = step === s
          const done = step > s
          return (
            <div key={s} className="flex items-center flex-1">
              <div className="flex flex-col items-center gap-1">
                <div
                  className={clsx(
                    'w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold border-2 transition-colors',
                    active ? 'bg-blue-600 border-blue-600 text-white'
                      : done ? 'bg-green-500 border-green-500 text-white'
                      : 'bg-white border-gray-300 text-gray-400'
                  )}
                >
                  {done ? '✓' : s}
                </div>
                <span className={clsx('text-xs', active ? 'text-blue-700 font-semibold' : 'text-gray-500')}>
                  {label}
                </span>
              </div>
              {i < STEP_LABELS.length - 1 && (
                <div className={clsx('flex-1 h-0.5 mb-4', done ? 'bg-green-400' : 'bg-gray-200')} />
              )}
            </div>
          )
        })}
      </div>

      {/* Step content */}
      <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm">
        {step === 1 && (
          <Step1
            selected={selectedModel}
            onSelect={setSelectedModel}
            engine={engine}
            onEngine={setEngine}
          />
        )}
        {step === 2 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-gray-900">Upload Image</h2>
            {/* Dropzone */}
            <div
              {...getRootProps()}
              className={clsx(
                'border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition-colors',
                isDragActive ? 'border-blue-500 bg-blue-50' : 'border-gray-300 hover:border-gray-400'
              )}
            >
              <input {...getInputProps()} />
              {imageFile ? (
                <div className="space-y-2">
                  <img
                    src={URL.createObjectURL(imageFile)}
                    alt="Preview"
                    className="max-h-40 mx-auto rounded border"
                  />
                  <div className="text-sm text-gray-700">{imageFile.name}</div>
                </div>
              ) : (
                <div className="text-sm text-gray-500">
                  {isDragActive ? 'Drop image here…' : 'Drag & drop an image or click to browse'}
                </div>
              )}
            </div>
            <div>
              <label className="block text-sm text-gray-700 mb-1">True Label (optional)</label>
              <input
                type="number"
                min={0}
                value={trueLabel}
                onChange={e => setTrueLabel(e.target.value)}
                className="w-32 border border-gray-300 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                placeholder="e.g. 0"
              />
            </div>
            {sample && (
              <div className="text-sm text-green-700 bg-green-50 border border-green-200 rounded-md px-3 py-2">
                Sample uploaded: {sample.id.slice(0, 8)}… ({sample.width}x{sample.height})
              </div>
            )}
          </div>
        )}

        {step === 3 && (
          <div className="space-y-6">
            <h2 className="text-lg font-semibold text-gray-900">Configure Attacks</h2>
            {/* Presets */}
            <div>
              <div className="text-sm font-medium text-gray-700 mb-2">Preset</div>
              <div className="flex gap-2 flex-wrap">
                {PRESETS.map(p => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => applyPreset(p.id)}
                    title={p.description}
                    className={clsx(
                      'px-3 py-1.5 text-sm rounded-md border transition-colors',
                      selectedPreset === p.id
                        ? 'bg-blue-600 text-white border-blue-600'
                        : 'bg-white text-gray-700 border-gray-300 hover:border-gray-400'
                    )}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Attack picker */}
            <AttackCatalogPicker
              attacks={allAttacks}
              selected={selectedAttacks}
              engine={engine}
              onToggle={toggleAttack}
            />

            {/* Per-attack param editors */}
            {allAttacks
              .filter(a => selectedAttacks.has(a.id))
              .map(attack => (
                <div key={attack.id} className="bg-gray-50 rounded-lg p-4 border space-y-4">
                  <AttackParamEditor
                    attack={attack}
                    params={attackParams[attack.id] ?? {}}
                    onChange={p => setAttackParams(prev => ({ ...prev, [attack.id]: p }))}
                  />
                  <div className="border-t pt-4">
                    <div className="text-sm font-medium text-gray-700 mb-2">Epsilon Grid</div>
                    <EpsilonGridBuilder
                      value={epsilonGrids[attack.id] ?? { mode: 'single', value: 0.03 }}
                      onChange={g => setEpsilonGrids(prev => ({ ...prev, [attack.id]: g }))}
                    />
                  </div>
                </div>
              ))}
          </div>
        )}

        {step === 4 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-gray-900">Review & Launch</h2>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <Dt>Model</Dt>
              <Dd>{selectedModel?.name ?? '—'} ({selectedModel?.framework})</Dd>
              <Dt>Engine</Dt>
              <Dd>{engine}</Dd>
              <Dt>Sample</Dt>
              <Dd>{sample?.filename ?? imageFile?.name ?? '—'}</Dd>
              <Dt>Attacks ({selectedAttacks.size})</Dt>
              <Dd>{Array.from(selectedAttacks).join(', ')}</Dd>
            </dl>
            {error && (
              <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">{error}</p>
            )}
          </div>
        )}
      </div>

      {/* Nav buttons */}
      <div className="flex justify-between">
        <button
          type="button"
          onClick={() => { setStep(s => (s > 1 ? ((s - 1) as Step) : s)); setError(null) }}
          disabled={step === 1}
          className="px-4 py-2 text-sm font-medium text-gray-700 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-40"
        >
          Back
        </button>
        <button
          type="button"
          onClick={handleNext}
          disabled={!canAdvance() || uploadSampleMut.isPending || createRunMut.isPending}
          className="px-5 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50"
        >
          {step === 4
            ? createRunMut.isPending ? 'Launching…' : 'Launch Run'
            : step === 2 && imageFile && !sample
            ? uploadSampleMut.isPending ? 'Uploading…' : 'Upload & Continue'
            : 'Continue'}
        </button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Step 1: model selector
// ---------------------------------------------------------------------------

function Step1({
  selected,
  onSelect,
  engine,
  onEngine,
}: {
  selected: ModelMeta | null
  onSelect: (m: ModelMeta) => void
  engine: EngineType
  onEngine: (e: EngineType) => void
}) {
  const { data: models = [], isLoading: loading } = useQuery<ModelMeta[]>({
    queryKey: ['models-list'],
    queryFn: async () => {
      const resp = await fetch('/v1/models')
      if (!resp.ok) return []
      return resp.json()
    },
  })

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold text-gray-900">Select Model</h2>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">Engine</label>
        <div className="flex gap-3">
          {(['art', 'foolbox'] as EngineType[]).map(e => (
            <button
              key={e}
              type="button"
              onClick={() => onEngine(e)}
              className={clsx(
                'px-4 py-2 text-sm rounded-md border font-medium transition-colors',
                engine === e
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-gray-700 border-gray-300 hover:border-gray-400'
              )}
            >
              {e === 'art' ? 'ART (IBM)' : 'Foolbox'}
            </button>
          ))}
        </div>
      </div>

      {loading && <div className="text-sm text-gray-500">Loading models…</div>}
      {!loading && models.length === 0 && (
        <div className="text-sm text-gray-500 py-4 text-center border border-dashed rounded-lg">
          No models found. <a href="/models" className="text-blue-600 underline">Upload a model</a> first.
        </div>
      )}
      <div className="space-y-2">
        {models.map(model => (
          <button
            key={model.id}
            type="button"
            onClick={() => onSelect(model)}
            className={clsx(
              'w-full text-left px-4 py-3 rounded-lg border-2 transition-all',
              selected?.id === model.id
                ? 'border-blue-500 bg-blue-50'
                : 'border-gray-200 hover:border-gray-300 bg-white'
            )}
          >
            <div className="flex items-center gap-2">
              <span className="font-medium text-sm text-gray-900">{model.name}</span>
              <span className="text-xs px-2 py-0.5 rounded-full bg-blue-100 text-blue-700">{model.framework}</span>
              {model.validated && (
                <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700">Validated</span>
              )}
            </div>
            <div className="text-xs text-gray-400 mt-0.5 font-mono">{model.id}</div>
          </button>
        ))}
      </div>
    </div>
  )
}

function Dt({ children }: { children: React.ReactNode }) {
  return <dt className="font-medium text-gray-600">{children}</dt>
}
function Dd({ children }: { children: React.ReactNode }) {
  return <dd className="text-gray-900">{children}</dd>
}
