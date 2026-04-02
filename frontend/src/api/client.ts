import axios, { type AxiosInstance } from 'axios'
import type {
  ArtifactRef,
  AttackCatalogItem,
  Framework,
  ModelCreate,
  ModelMeta,
  ModelValidateResult,
  ResultSummary,
  RunCreate,
  RunStatus,
  SampleMeta,
} from './types'

// ---------------------------------------------------------------------------
// Axios instance
// ---------------------------------------------------------------------------

const BASE_URL = import.meta.env.VITE_API_URL ?? ''

const api: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  headers: {
    Accept: 'application/json',
  },
})

// ---------------------------------------------------------------------------
// Catalog
// ---------------------------------------------------------------------------

export const getFrameworks = (): Promise<Framework[]> =>
  api.get<Framework[]>('/v1/catalog/frameworks').then(r => r.data)

export const getAttacks = (): Promise<AttackCatalogItem[]> =>
  api.get<AttackCatalogItem[]>('/v1/catalog/attacks').then(r => r.data)

// ---------------------------------------------------------------------------
// Models
// ---------------------------------------------------------------------------

export const getModels = (): Promise<ModelMeta[]> =>
  api.get<ModelMeta[]>('/v1/models').then(r => r.data)

export const uploadModel = (file: File, metadata: ModelCreate): Promise<ModelMeta> => {
  const form = new FormData()
  form.append('file', file)
  form.append('metadata', JSON.stringify(metadata))
  return api.post<ModelMeta>('/v1/models', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }).then(r => r.data)
}

export const getModel = (modelId: string): Promise<ModelMeta> =>
  api.get<ModelMeta>(`/v1/models/${modelId}`).then(r => r.data)

export const validateModel = (modelId: string): Promise<ModelValidateResult> =>
  api.post<ModelValidateResult>(`/v1/models/${modelId}/validate`).then(r => r.data)

export const deleteModel = (modelId: string): Promise<void> =>
  api.delete(`/v1/models/${modelId}`).then(() => undefined)

// ---------------------------------------------------------------------------
// Samples
// ---------------------------------------------------------------------------

export const uploadSample = (
  file: File,
  opts?: { trueLabel?: number; trueLabelName?: string; tags?: string[] }
): Promise<SampleMeta> => {
  const form = new FormData()
  form.append('file', file)
  if (opts?.trueLabel !== undefined) form.append('true_label', String(opts.trueLabel))
  if (opts?.trueLabelName) form.append('true_label_name', opts.trueLabelName)
  if (opts?.tags) form.append('tags', JSON.stringify(opts.tags))
  return api.post<SampleMeta>('/v1/samples', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }).then(r => r.data)
}

export const getSample = (sampleId: string): Promise<SampleMeta> =>
  api.get<SampleMeta>(`/v1/samples/${sampleId}`).then(r => r.data)

// ---------------------------------------------------------------------------
// Runs
// ---------------------------------------------------------------------------

export const createRun = (payload: RunCreate): Promise<RunStatus> =>
  api.post<RunStatus>('/v1/runs', payload).then(r => r.data)

export const getRun = (runId: string): Promise<RunStatus> =>
  api.get<RunStatus>(`/v1/runs/${runId}`).then(r => r.data)

export const cancelRun = (runId: string): Promise<RunStatus> =>
  api.post<RunStatus>(`/v1/runs/${runId}/cancel`).then(r => r.data)

// ---------------------------------------------------------------------------
// Results
// ---------------------------------------------------------------------------

export const getRunResults = (runId: string): Promise<ResultSummary[]> =>
  api.get<ResultSummary[]>(`/v1/runs/${runId}/results`).then(r => r.data)

export const getResult = (resultId: string): Promise<ResultSummary> =>
  api.get<ResultSummary>(`/v1/results/${resultId}`).then(r => r.data)

export const getArtifacts = (resultId: string): Promise<ArtifactRef> =>
  api.get<ArtifactRef>(`/v1/results/${resultId}/artifacts`).then(r => r.data)

// ---------------------------------------------------------------------------
// SSE helper
// ---------------------------------------------------------------------------

export interface SSEOptions {
  onEvent: (eventType: string, data: unknown) => void
  onError?: (err: Event) => void
  onOpen?: () => void
}

export function streamRunEvents(runId: string, opts: SSEOptions): () => void {
  const url = `${BASE_URL}/v1/runs/${runId}/events`
  const es = new EventSource(url)

  const TERMINAL_EVENTS = new Set(['run.completed', 'run.failed'])

  const handleMessage = (eventType: string) => (e: MessageEvent) => {
    let parsed: unknown = e.data
    try {
      parsed = JSON.parse(e.data as string)
    } catch {
      // keep raw string
    }
    opts.onEvent(eventType, parsed)
    if (TERMINAL_EVENTS.has(eventType)) {
      es.close()
    }
  }

  ;['run.started', 'attack.progress', 'run.completed', 'run.failed'].forEach(evt => {
    es.addEventListener(evt, handleMessage(evt) as EventListener)
  })

  // Fallback for generic 'message' events
  es.onmessage = handleMessage('message')

  if (opts.onOpen) es.onopen = opts.onOpen

  es.onerror = (e) => {
    opts.onError?.(e)
    // Reconnect is handled automatically by EventSource
  }

  // Return cleanup function
  return () => es.close()
}
