import { useState } from 'react'
import { clsx } from 'clsx'
import Tooltip from './Tooltip.tsx'
import type { AttackCatalogItem, AttackParamSchema } from '../api/types.ts'

// Detailed descriptions for common attack parameters
const PARAM_TOOLTIPS: Record<string, string> = {
  eps: 'Perturbation budget (epsilon). Controls the maximum allowed change to each pixel. Smaller values = more subtle attacks, larger values = more powerful but visible. Typical values: 0.01-0.3 for L-inf, 0.5-5.0 for L2.',
  eps_step: 'Step size per iteration. Controls how much the adversarial image changes in each optimization step. Should be smaller than eps. Rule of thumb: eps_step = eps / (max_iter / 4).',
  max_iter: 'Maximum number of optimization iterations. More iterations = stronger attack but slower execution. For FGSM: 1 (single-step). For PGD: 20-100. For C&W: 100-1000.',
  targeted: 'If enabled, the attack tries to make the model predict a specific target class instead of just any wrong class. Targeted attacks are harder but more dangerous in practice.',
  num_random_init: 'Number of random starting points. Higher values help escape local minima and find stronger adversarial examples. 0 = start from the original image. Recommended: 1-5.',
  batch_size: 'Number of images to process simultaneously. Higher values speed up computation but use more memory. Does not affect attack strength.',
  confidence: 'Confidence margin (kappa). How confident the adversarial classification should be. Higher values produce more robust adversarial examples but may require larger perturbations. Default: 0.',
  learning_rate: 'Optimization learning rate. Controls the speed of convergence. Too high = unstable, too low = slow. Default values are usually good.',
  binary_search_steps: 'Number of binary search steps to find the optimal trade-off between perturbation size and attack success. More steps = better results but slower.',
  initial_const: 'Initial value of the regularization constant. Controls the balance between minimizing perturbation and ensuring misclassification.',
  max_eval: 'Maximum number of model evaluations (queries). Important for black-box attacks where each query costs time/money. Higher = stronger attack.',
  init_eval: 'Number of evaluations for the initial boundary estimation. More evaluations = better starting point.',
  init_size: 'Number of random samples used for initialization. Larger values help find a better starting adversarial example.',
  norm: 'Distance metric: "l2" measures Euclidean distance, "linf" measures maximum pixel change. L-inf is more commonly used for adversarial robustness evaluation.',
  p_init: 'Initial proportion of pixels to perturb in Square Attack. Higher = more aggressive initial perturbation. Default: 0.8.',
  nb_restarts: 'Number of attack restarts with different random initializations. More restarts increase the chance of finding an adversarial example.',
  delta: 'Step size for orthogonal perturbation (Boundary Attack) or fooling rate threshold (Universal Perturbation). Controls the granularity of the boundary search.',
  epsilon: 'Overshoot parameter for numerical stability (DeepFool) or forward step size (Boundary Attack). Small values prevent overshooting the decision boundary.',
  step_adapt: 'Step adaptation factor. Controls how quickly the step size adapts during the attack. Values close to 1.0 = slow adaptation, smaller values = faster.',
  nb_grads: 'Number of class gradients computed per iteration in DeepFool. More gradients = better boundary approximation but slower. Default: 10.',
  theta: 'Perturbation magnitude per feature in JSMA. Controls how much each selected pixel is changed per iteration.',
  gamma: 'Maximum fraction of input features (pixels) that can be perturbed in JSMA. 1.0 = all pixels can be modified.',
  random_eps: 'If enabled, each sample in the batch gets a slightly different epsilon value. Helps find adversarial examples near the decision boundary.',
  abort_early: 'Stop the optimization early if convergence is detected. Saves time without sacrificing much attack strength.',
  use_resize: 'Use image resizing trick in ZOO attack. Reduces the number of coordinates to optimize by working on a smaller image first.',
  use_importance: 'Use importance sampling in ZOO attack. Focuses gradient estimation on the most important pixels, improving efficiency.',
  attacker: 'Base attack used internally by Universal Perturbation to generate per-sample perturbations. Options: deepfool, fgsm, pgd.',
  attacks_to_run: 'Comma-separated list of sub-attacks in AutoAttack ensemble. Leave empty to run all (APGD-CE, APGD-DLR, FAB, Square). Restrict to save time.',
}

interface AttackParamEditorProps {
  attack: AttackCatalogItem
  params: Record<string, number | boolean | string>
  onChange: (params: Record<string, number | boolean | string>) => void
}

export default function AttackParamEditor({ attack, params, onChange }: AttackParamEditorProps) {
  const [showAdvanced, setShowAdvanced] = useState(false)

  const basicParams = attack.parameter_schema.filter(p => !p.advanced)
  const advancedParams = attack.parameter_schema.filter(p => p.advanced)

  const set = (name: string, value: number | boolean | string) => {
    onChange({ ...params, [name]: value })
  }

  const visible = showAdvanced ? attack.parameter_schema : basicParams

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h5 className="text-sm font-semibold text-gray-800">{attack.display_name} Parameters</h5>
        {advancedParams.length > 0 && (
          <button
            type="button"
            onClick={() => setShowAdvanced(v => !v)}
            className="text-xs text-blue-600 hover:underline"
          >
            {showAdvanced ? 'Hide advanced' : `Show ${advancedParams.length} advanced`}
          </button>
        )}
      </div>

      <div className="space-y-3">
        {visible.map(param => (
          <ParamField
            key={param.name}
            schema={param}
            value={params[param.name] ?? param.default}
            onChange={v => set(param.name, v)}
          />
        ))}
      </div>
    </div>
  )
}

interface ParamFieldProps {
  schema: AttackParamSchema
  value: number | boolean | string
  onChange: (v: number | boolean | string) => void
}

function ParamField({ schema, value, onChange }: ParamFieldProps) {
  const tooltipText = PARAM_TOOLTIPS[schema.name] ?? schema.description ?? ''

  if (schema.type === 'boolean') {
    return (
      <div className="flex items-center justify-between">
        <label className="flex items-center text-sm text-gray-700">
          {schema.name}
          {tooltipText && <Tooltip text={tooltipText} />}
        </label>
        <button
          type="button"
          onClick={() => onChange(!value)}
          className={clsx(
            'relative inline-flex h-5 w-9 items-center rounded-full transition-colors focus:outline-none',
            value ? 'bg-blue-600' : 'bg-gray-200'
          )}
        >
          <span
            className={clsx(
              'inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform',
              value ? 'translate-x-4' : 'translate-x-1'
            )}
          />
        </button>
      </div>
    )
  }

  if (schema.type === 'number' && schema.minimum !== undefined && schema.maximum !== undefined) {
    const numVal = Number(value)
    return (
      <div>
        <div className="flex justify-between items-center mb-1">
          <label className="flex items-center text-sm text-gray-700">
            {schema.name}
            {tooltipText && <Tooltip text={tooltipText} />}
          </label>
          <span className="text-xs font-mono text-gray-600">{numVal.toFixed(4)}</span>
        </div>
        <input
          type="range"
          min={schema.minimum}
          max={schema.maximum}
          step={(schema.maximum - schema.minimum) / 200}
          value={numVal}
          onChange={e => onChange(Number(e.target.value))}
          className="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
        />
      </div>
    )
  }

  if (schema.type === 'integer' && schema.minimum !== undefined && schema.maximum !== undefined) {
    const intVal = Math.round(Number(value))
    const range = schema.maximum - schema.minimum
    if (range <= 100) {
      return (
        <div>
          <div className="flex justify-between items-center mb-1">
            <label className="flex items-center text-sm text-gray-700">
              {schema.name}
              {tooltipText && <Tooltip text={tooltipText} />}
            </label>
            <span className="text-xs font-mono text-gray-600">{intVal}</span>
          </div>
          <input
            type="range"
            min={schema.minimum}
            max={schema.maximum}
            step={1}
            value={intVal}
            onChange={e => onChange(Number(e.target.value))}
            className="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
          />
        </div>
      )
    }
  }

  // Default: text/number input
  return (
    <div>
      <label className="flex items-center text-sm text-gray-700 mb-1">
        {schema.name}
        {tooltipText && <Tooltip text={tooltipText} />}
      </label>
      <input
        type={schema.type === 'string' ? 'text' : 'number'}
        value={String(value)}
        min={schema.minimum}
        max={schema.maximum}
        step={schema.type === 'integer' ? 1 : 'any'}
        onChange={e =>
          onChange(
            schema.type === 'integer'
              ? Math.round(Number(e.target.value))
              : schema.type === 'number'
              ? Number(e.target.value)
              : e.target.value
          )
        }
        className="w-full border border-gray-300 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
      />
    </div>
  )
}
