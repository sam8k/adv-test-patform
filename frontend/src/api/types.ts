// ============================================================
// API types — mirrors the Pydantic schemas in backend/app/models/schemas.py
// ============================================================

// ---------------------------------------------------------------------------
// Catalog
// ---------------------------------------------------------------------------

export interface Framework {
  id: string
  display_name: string
  supports_gradients: boolean
  description: string
}

export interface AttackParamSchema {
  name: string
  type: 'number' | 'integer' | 'boolean' | 'string'
  default: number | boolean | string
  minimum?: number
  maximum?: number
  description: string
  advanced: boolean
}

export interface AttackCatalogItem {
  id: string
  display_name: string
  category: 'gradient' | 'score' | 'decision' | 'universal'
  threat_model: 'whitebox' | 'blackbox' | 'agnostic'
  supported_engines: string[]
  supports_targeted: boolean
  parameter_schema: AttackParamSchema[]
  description: string
}

// ---------------------------------------------------------------------------
// Models
// ---------------------------------------------------------------------------

export interface PreprocessingConfig {
  mean: number[]
  std: number[]
  axis: number
}

export interface ModelMeta {
  id: string
  name: string
  description?: string
  framework: 'pytorch' | 'tensorflow' | 'onnx' | 'blackbox'
  format: string
  input_shape?: number[]
  num_classes?: number
  class_labels?: string[]
  preprocessing?: PreprocessingConfig
  bounds: [number, number]
  artifact_sha256?: string
  artifact_size_bytes?: number
  endpoint_url?: string
  trust_level: 'trusted' | 'untrusted'
  validated: boolean
  created_at: string
  updated_at: string
}

export interface ModelCreate {
  name: string
  description?: string
  framework: ModelMeta['framework']
  format: string
  input_shape?: number[]
  num_classes?: number
  class_labels?: string[]
  preprocessing?: PreprocessingConfig
  bounds: [number, number]
  endpoint_url?: string
  trust_level: 'trusted' | 'untrusted'
}

export interface ModelValidateResult {
  model_id: string
  success: boolean
  output_shape?: number[]
  message: string
}

// ---------------------------------------------------------------------------
// Samples
// ---------------------------------------------------------------------------

export interface SampleMeta {
  id: string
  filename: string
  content_type: string
  width?: number
  height?: number
  channels?: number
  true_label?: number
  true_label_name?: string
  artifact_key: string
  artifact_sha256?: string
  artifact_size_bytes?: number
  tags?: string[]
  created_at: string
}

// ---------------------------------------------------------------------------
// Runs
// ---------------------------------------------------------------------------

export type EpsilonMode = 'single' | 'linspace' | 'custom'

export interface EpsilonGrid {
  mode: EpsilonMode
  value?: number      // single
  min?: number        // linspace
  max?: number        // linspace
  steps?: number      // linspace
  values?: number[]   // custom
}

export interface AttackConfig {
  attack_id: string
  params: Record<string, number | boolean | string>
  epsilon_grid?: EpsilonGrid
}

export type EngineType = 'art' | 'foolbox'

export interface RunCreate {
  model_id: string
  sample_id: string
  engine: EngineType
  attacks: AttackConfig[]
}

export type RunStatusType = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface RunStatus {
  id: string
  model_id: string
  sample_id: string
  engine: EngineType
  status: RunStatusType
  progress: number
  current_attack?: string
  attack_configs?: Record<string, unknown>[]
  job_id?: string
  error_message?: string
  started_at?: string
  finished_at?: string
  created_at: string
}

// ---------------------------------------------------------------------------
// SSE Events
// ---------------------------------------------------------------------------

export interface SSERunStarted {
  run_id: string
  total_attacks: number
}

export interface SSEAttackProgress {
  run_id: string
  attack_id: string
  attack_index: number
  total_attacks: number
  epsilon?: number
  message: string
}

export interface SSERunCompleted {
  run_id: string
  status: 'completed' | 'failed'
  message: string
}

export type SSEEventData = SSERunStarted | SSEAttackProgress | SSERunCompleted

export interface SSEEvent {
  event: string
  data: SSEEventData
}

// ---------------------------------------------------------------------------
// Results
// ---------------------------------------------------------------------------

export interface RobustAccuracyPoint {
  epsilon: number
  robust_accuracy: number
}

export interface ResultSummary {
  id: string
  run_id: string
  attack_id: string
  epsilon?: number
  success: boolean
  clean_label?: number
  adv_label?: number
  clean_confidence?: number
  adv_confidence?: number
  norm_l0?: number
  norm_l1?: number
  norm_l2?: number
  norm_linf?: number
  robust_accuracy_curve?: RobustAccuracyPoint[]
  attack_params?: Record<string, unknown>
  epsilons_used?: number[]
  created_at: string
}

export interface ArtifactRef {
  result_id: string
  original_url?: string
  adversarial_url?: string
  heatmap_url?: string
  ttl_seconds: number
}

// ---------------------------------------------------------------------------
// Error envelope
// ---------------------------------------------------------------------------

export interface ApiError {
  error: {
    code: string
    message: string
    details?: Record<string, unknown>
  }
}

// ---------------------------------------------------------------------------
// Preset attack configs
// ---------------------------------------------------------------------------

export type PresetId = 'baseline' | 'blackbox_only' | 'strong' | 'custom'

export interface AttackPreset {
  id: PresetId
  label: string
  description: string
  attacks: AttackConfig[]
}
