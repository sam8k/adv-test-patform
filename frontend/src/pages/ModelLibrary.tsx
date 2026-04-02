import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { deleteModel, getModels, uploadModel, validateModel } from '../api/client.ts'
import ModelUploadForm from '../components/ModelUploadForm.tsx'
import type { ModelCreate, ModelMeta } from '../api/types.ts'

export default function ModelLibrary() {
  const [showUpload, setShowUpload] = useState(false)
  const qc = useQueryClient()

  const { data: models, isLoading, error } = useQuery<ModelMeta[]>({
    queryKey: ['models'],
    queryFn: getModels,
    staleTime: 10_000,
  })

  const uploadMut = useMutation({
    mutationFn: ({ file, meta }: { file: File | null; meta: ModelCreate }) =>
      uploadModel(file!, meta),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['models'] })
      setShowUpload(false)
    },
  })

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteModel(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['models'] })
    },
  })

  const validateMut = useMutation({
    mutationFn: (id: string) => validateModel(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['models'] }),
  })

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Model Library</h1>
          <p className="text-sm text-gray-500 mt-1">
            Upload and manage model artifacts for adversarial evaluation.
          </p>
        </div>
        <button
          onClick={() => setShowUpload(v => !v)}
          className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700"
        >
          {showUpload ? 'Cancel' : '+ Upload Model'}
        </button>
      </div>

      {/* Upload form */}
      {showUpload && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Upload Model</h2>
          <ModelUploadForm
            loading={uploadMut.isPending}
            onCancel={() => setShowUpload(false)}
            onSubmit={async (file, meta) => {
              await uploadMut.mutateAsync({ file, meta })
            }}
          />
          {uploadMut.isError && (
            <p className="mt-3 text-sm text-red-600">{String(uploadMut.error)}</p>
          )}
        </div>
      )}

      {/* Model list */}
      {isLoading && (
        <div className="text-sm text-gray-500 text-center py-12">Loading models…</div>
      )}
      {error && (
        <div className="text-sm text-red-600 text-center py-12">Failed to load models.</div>
      )}
      {!isLoading && !error && (!models || models.length === 0) && (
        <div className="text-center py-16 bg-white rounded-xl border border-dashed border-gray-300">
          <div className="text-4xl mb-3">🗂️</div>
          <div className="text-gray-600 font-medium">No models yet</div>
          <div className="text-sm text-gray-400 mt-1">
            Upload a model to get started.
          </div>
        </div>
      )}
      {models && models.length > 0 && (
        <div className="grid gap-4">
          {models.map(model => (
            <ModelCard
              key={model.id}
              model={model}
              onDelete={() => deleteMut.mutate(model.id)}
              onValidate={() => validateMut.mutate(model.id)}
              validating={validateMut.isPending && validateMut.variables === model.id}
              deleting={deleteMut.isPending && deleteMut.variables === model.id}
            />
          ))}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// ModelCard
// ---------------------------------------------------------------------------

interface ModelCardProps {
  model: ModelMeta
  onDelete: () => void
  onValidate: () => void
  validating: boolean
  deleting: boolean
}

function ModelCard({ model, onDelete, onValidate, validating, deleting }: ModelCardProps) {
  const sizeKb = model.artifact_size_bytes
    ? (model.artifact_size_bytes / 1024).toFixed(1)
    : null

  return (
    <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm flex items-start gap-4">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <h3 className="font-semibold text-gray-900 text-sm">{model.name}</h3>
          <span className="text-xs px-2 py-0.5 rounded-full bg-blue-100 text-blue-700 font-medium">
            {model.framework}
          </span>
          <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">
            {model.format}
          </span>
          {model.validated ? (
            <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700">
              Validated
            </span>
          ) : (
            <span className="text-xs px-2 py-0.5 rounded-full bg-amber-100 text-amber-700">
              Not validated
            </span>
          )}
          {model.trust_level === 'trusted' && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-orange-100 text-orange-700">
              Trusted
            </span>
          )}
        </div>

        {model.description && (
          <p className="text-xs text-gray-500 mt-1 line-clamp-1">{model.description}</p>
        )}

        <div className="flex items-center gap-4 mt-2 text-xs text-gray-400 flex-wrap">
          {model.input_shape && (
            <span>Shape: <span className="font-mono">[{model.input_shape.join(', ')}]</span></span>
          )}
          {model.num_classes && <span>Classes: {model.num_classes}</span>}
          {sizeKb && <span>{sizeKb} KB</span>}
          <span className="font-mono text-gray-300">{model.id.slice(0, 8)}…</span>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={onValidate}
          disabled={validating}
          className="px-3 py-1.5 text-xs font-medium border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50"
        >
          {validating ? 'Validating…' : 'Validate'}
        </button>
        <button
          onClick={onDelete}
          disabled={deleting}
          className="px-3 py-1.5 text-xs font-medium text-red-600 border border-red-200 rounded-md hover:bg-red-50 disabled:opacity-50"
        >
          {deleting ? '…' : 'Delete'}
        </button>
      </div>
    </div>
  )
}
