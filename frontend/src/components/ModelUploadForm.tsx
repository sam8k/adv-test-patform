import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { clsx } from 'clsx'
import { FieldLabel } from './Tooltip.tsx'
import type { ModelCreate } from '../api/types.ts'

interface ModelUploadFormProps {
  onSubmit: (file: File | null, meta: ModelCreate) => Promise<void>
  onCancel: () => void
  loading?: boolean
}

const FRAMEWORKS = ['pytorch', 'tensorflow', 'onnx', 'blackbox'] as const
const FORMATS = ['onnx', 'savedmodel', 'h5', 'keras', 'tflite', 'endpoint'] as const

export default function ModelUploadForm({ onSubmit, onCancel, loading }: ModelUploadFormProps) {
  const [file, setFile] = useState<File | null>(null)
  const [meta, setMeta] = useState<ModelCreate>({
    name: '',
    framework: 'onnx',
    format: 'onnx',
    input_shape: [3, 224, 224],
    num_classes: 1000,
    bounds: [0.0, 1.0],
    trust_level: 'untrusted',
  })
  const [usePreprocessing, setUsePreprocessing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const onDrop = useCallback((accepted: File[]) => {
    if (accepted[0]) setFile(accepted[0])
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    multiple: false,
    accept: {
      'application/octet-stream': ['.onnx', '.h5', '.pb', '.tflite'],
      'application/zip': ['.zip'],
    },
  })

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!meta.name.trim()) {
      setError('Model name is required.')
      return
    }
    if (meta.framework !== 'blackbox' && !file) {
      setError('Please upload a model file.')
      return
    }

    const finalMeta: ModelCreate = {
      ...meta,
      preprocessing: usePreprocessing
        ? { mean: [0.485, 0.456, 0.406], std: [0.229, 0.224, 0.225], axis: -3 }
        : undefined,
    }

    try {
      await onSubmit(file, finalMeta)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Upload failed')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {/* Name */}
      <div>
        <FieldLabel label="Model Name *" tooltip="A human-readable name to identify this model in the platform. Example: 'ResNet-50 ImageNet' or 'MobileNet v2 Custom'." />
        <input
          type="text"
          value={meta.name}
          onChange={e => setMeta(m => ({ ...m, name: e.target.value }))}
          className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          placeholder="e.g. ResNet-50 ImageNet"
          required
        />
      </div>

      {/* Description */}
      <div>
        <FieldLabel label="Description" tooltip="Optional notes about the model — its architecture, training data, or intended use case. Helps you remember the context when running attacks later." />
        <textarea
          value={meta.description ?? ''}
          onChange={e => setMeta(m => ({ ...m, description: e.target.value }))}
          rows={2}
          className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          placeholder="Optional description..."
        />
      </div>

      {/* Framework + Format */}
      <div className="grid grid-cols-2 gap-4">
        <div>
          <FieldLabel label="Framework *" tooltip="The ML framework the model was trained with. ONNX = safest (black-box, no code execution). PyTorch/TensorFlow = enables gradient-based attacks but requires trusted mode. Black-Box = remote HTTP prediction endpoint." />
          <select
            value={meta.framework}
            onChange={e => setMeta(m => ({ ...m, framework: e.target.value as ModelCreate['framework'] }))}
            className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {FRAMEWORKS.map(f => (
              <option key={f} value={f}>{f === 'onnx' ? 'ONNX (recommended)' : f === 'blackbox' ? 'Black-Box HTTP' : f}</option>
            ))}
          </select>
        </div>
        <div>
          <FieldLabel label="Format *" tooltip="The file format of your model artifact. Choose the format matching your upload: .onnx for ONNX models, .h5 for Keras, savedmodel for TensorFlow SavedModel (as .zip), endpoint for HTTP APIs." />
          <select
            value={meta.format}
            onChange={e => setMeta(m => ({ ...m, format: e.target.value }))}
            className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {FORMATS.map(f => (
              <option key={f} value={f}>{f}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Input shape */}
      <div>
        <FieldLabel label="Input Shape (C, H, W)" tooltip="The expected input tensor dimensions: Channels (usually 3 for RGB), Height, and Width. For ImageNet models this is typically 3, 224, 224. ResNet/VGG use 224x224, Inception uses 299x299, EfficientNet varies by variant." />
        <div className="flex gap-2">
          {[0, 1, 2].map(i => (
            <input
              key={i}
              type="number"
              min={1}
              value={meta.input_shape?.[i] ?? ''}
              onChange={e => {
                const shape = [...(meta.input_shape ?? [3, 224, 224])]
                shape[i] = Number(e.target.value)
                setMeta(m => ({ ...m, input_shape: shape }))
              }}
              className="w-24 border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              placeholder={['C', 'H', 'W'][i]}
            />
          ))}
        </div>
      </div>

      {/* Num classes + bounds */}
      <div className="grid grid-cols-2 gap-4">
        <div>
          <FieldLabel label="Number of Classes" tooltip="The number of output classes the model predicts. ImageNet = 1000, CIFAR-10 = 10, CIFAR-100 = 100, binary classification = 2. Must match the model's output layer size." />
          <input
            type="number"
            min={2}
            value={meta.num_classes ?? ''}
            onChange={e => setMeta(m => ({ ...m, num_classes: Number(e.target.value) }))}
            className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <div>
          <FieldLabel label="Pixel Bounds [min, max]" tooltip="The valid range of pixel values the model expects. Most models use [0.0, 1.0] (pixels normalized to 0-1). Some models use [0, 255] (raw pixel values). If unsure, check how the model was trained. Adversarial perturbations are clipped to this range." />
          <div className="flex gap-2">
            {[0, 1].map(i => (
              <input
                key={i}
                type="number"
                step="0.1"
                value={meta.bounds[i]}
                onChange={e => {
                  const b = [...meta.bounds] as [number, number]
                  b[i] = Number(e.target.value)
                  setMeta(m => ({ ...m, bounds: b }))
                }}
                className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            ))}
          </div>
        </div>
      </div>

      {/* Preprocessing toggle */}
      <div className="flex items-start gap-3 p-3 bg-gray-50 rounded-lg border">
        <input
          id="preprocessing"
          type="checkbox"
          checked={usePreprocessing}
          onChange={e => setUsePreprocessing(e.target.checked)}
          className="h-4 w-4 mt-0.5 rounded border-gray-300 text-blue-600"
        />
        <div>
          <label htmlFor="preprocessing" className="text-sm font-medium text-gray-700 cursor-pointer">
            Apply ImageNet preprocessing
          </label>
          <p className="text-xs text-gray-500 mt-0.5">
            Normalizes inputs using ImageNet mean=[0.485, 0.456, 0.406] and std=[0.229, 0.224, 0.225]. Enable this if your model was trained on ImageNet-normalized data (most torchvision models). Leave unchecked if your model expects raw [0,1] pixels.
          </p>
        </div>
      </div>

      {/* Endpoint URL (blackbox only) */}
      {meta.framework === 'blackbox' && (
        <div>
          <FieldLabel label="Prediction Endpoint URL *" tooltip='The HTTP endpoint that accepts JSON input and returns predictions. The platform posts input tensors and expects probability arrays back. Must be accessible from the Docker network.' />
          <input
            type="url"
            value={meta.endpoint_url ?? ''}
            onChange={e => setMeta(m => ({ ...m, endpoint_url: e.target.value }))}
            className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="http://my-model-server/predict"
          />
        </div>
      )}

      {/* Trust level */}
      <div>
        <FieldLabel label="Trust Level" tooltip="UNTRUSTED (default): Only allows safe formats (ONNX, HDF5). Blocks pickle-based files (.pt, .pth) which can execute arbitrary code. TRUSTED: Allows all formats including PyTorch pickle. Only use this for models you built yourself or received from a verified source." />
        <select
          value={meta.trust_level}
          onChange={e => setMeta(m => ({ ...m, trust_level: e.target.value as 'trusted' | 'untrusted' }))}
          className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="untrusted">Untrusted (safe formats only - recommended)</option>
          <option value="trusted">Trusted (allows PyTorch .pt / pickle - caution)</option>
        </select>
      </div>

      {/* File drop zone */}
      {meta.framework !== 'blackbox' && (
        <div
          {...getRootProps()}
          className={clsx(
            'border-2 border-dashed rounded-lg p-6 text-center cursor-pointer transition-colors',
            isDragActive ? 'border-blue-500 bg-blue-50' : 'border-gray-300 hover:border-gray-400'
          )}
        >
          <input {...getInputProps()} />
          {file ? (
            <div className="text-sm text-gray-700">
              <span className="font-medium">Selected:</span> {file.name}{' '}
              <span className="text-gray-500">({(file.size / 1024).toFixed(1)} KB)</span>
            </div>
          ) : isDragActive ? (
            <p className="text-sm text-blue-600">Drop the model file here...</p>
          ) : (
            <p className="text-sm text-gray-500">
              Drag and drop a model file here, or click to browse.
              <br />
              <span className="text-xs text-gray-400">Supported: .onnx, .h5, .pb, .tflite, .zip (SavedModel)</span>
            </p>
          )}
        </div>
      )}

      {/* Error */}
      {error && (
        <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
          {error}
        </p>
      )}

      {/* Actions */}
      <div className="flex justify-end gap-3 pt-2">
        <button type="button" onClick={onCancel} className="px-4 py-2 text-sm font-medium text-gray-700 border border-gray-300 rounded-md hover:bg-gray-50">
          Cancel
        </button>
        <button type="submit" disabled={loading} className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50">
          {loading ? 'Uploading...' : 'Upload Model'}
        </button>
      </div>
    </form>
  )
}
