import { useState } from 'react'
import HeatmapRenderer from './HeatmapRenderer.tsx'
import type { ArtifactRef, ResultSummary } from '../api/types.ts'

interface ImageCompareViewerProps {
  artifacts: ArtifactRef
  result: ResultSummary
  classLabels?: string[]
}

export default function ImageCompareViewer({
  artifacts,
  result,
  classLabels,
}: ImageCompareViewerProps) {
  const [zoom, setZoom] = useState(1)
  const [overlay, setOverlay] = useState(false)

  const labelName = (idx?: number) =>
    idx !== undefined ? (classLabels?.[idx] ?? `Class ${idx}`) : '—'

  return (
    <div className="space-y-4">
      {/* Controls */}
      <div className="flex items-center gap-4 flex-wrap">
        <div className="flex items-center gap-2">
          <label className="text-sm text-gray-700">Zoom</label>
          <input
            type="range"
            min={0.5}
            max={4}
            step={0.25}
            value={zoom}
            onChange={e => setZoom(Number(e.target.value))}
            className="w-28 accent-blue-600"
          />
          <span className="text-xs text-gray-500 font-mono">{zoom.toFixed(2)}x</span>
        </div>
        <label className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
          <input
            type="checkbox"
            checked={overlay}
            onChange={e => setOverlay(e.target.checked)}
            className="rounded"
          />
          Overlay perturbation
        </label>
      </div>

      {/* Image panels */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 overflow-x-auto">
        {/* Original */}
        <div className="image-panel">
          <div className="text-xs font-semibold text-gray-600 uppercase tracking-wide">Original</div>
          {artifacts.original_url ? (
            <div
              className="overflow-hidden border rounded"
              style={{ width: 224 * zoom, height: 224 * zoom, maxWidth: '100%' }}
            >
              <img
                src={artifacts.original_url}
                alt="Original"
                className="object-contain w-full h-full"
                style={{ imageRendering: zoom > 2 ? 'pixelated' : 'auto' }}
              />
            </div>
          ) : (
            <NoImage />
          )}
          <div className="text-center">
            <div className="text-xs text-gray-500">Predicted</div>
            <div className="text-sm font-semibold text-green-700">{labelName(result.clean_label)}</div>
            {result.clean_confidence !== undefined && (
              <div className="text-xs text-gray-400">{(result.clean_confidence * 100).toFixed(1)}%</div>
            )}
          </div>
        </div>

        {/* Adversarial */}
        <div className="image-panel">
          <div className="text-xs font-semibold text-gray-600 uppercase tracking-wide">Adversarial</div>
          {artifacts.adversarial_url ? (
            <div
              className="overflow-hidden border rounded relative"
              style={{ width: 224 * zoom, height: 224 * zoom, maxWidth: '100%' }}
            >
              <img
                src={artifacts.adversarial_url}
                alt="Adversarial"
                className="object-contain w-full h-full"
                style={{ imageRendering: zoom > 2 ? 'pixelated' : 'auto' }}
              />
              {overlay && artifacts.heatmap_url && (
                <img
                  src={artifacts.heatmap_url}
                  alt="Heatmap overlay"
                  className="absolute inset-0 w-full h-full object-contain"
                  style={{ opacity: 0.45, mixBlendMode: 'multiply' }}
                />
              )}
            </div>
          ) : (
            <NoImage />
          )}
          <div className="text-center">
            <div className="text-xs text-gray-500">Predicted</div>
            <div className={`text-sm font-semibold ${result.success ? 'text-red-700' : 'text-green-700'}`}>
              {labelName(result.adv_label)}
            </div>
            {result.adv_confidence !== undefined && (
              <div className="text-xs text-gray-400">{(result.adv_confidence * 100).toFixed(1)}%</div>
            )}
            {result.success && (
              <div className="text-xs mt-0.5 px-1.5 py-0.5 bg-red-100 text-red-600 rounded-full inline-block">
                Fooled
              </div>
            )}
          </div>
        </div>

        {/* Heatmap */}
        <div className="image-panel">
          <div className="text-xs font-semibold text-gray-600 uppercase tracking-wide">
            Perturbation Heatmap
          </div>
          {artifacts.heatmap_url ? (
            <HeatmapRenderer
              url={artifacts.heatmap_url}
              zoom={zoom}
              normL2={result.norm_l2}
              normLinf={result.norm_linf}
            />
          ) : (
            <NoImage />
          )}
        </div>
      </div>

      {/* Norm summary */}
      <div className="flex gap-4 text-xs text-gray-600 flex-wrap">
        <span>L0: <span className="font-mono font-medium">{result.norm_l0?.toFixed(0) ?? '—'}</span></span>
        <span>L1: <span className="font-mono font-medium">{result.norm_l1?.toFixed(5) ?? '—'}</span></span>
        <span>L2: <span className="font-mono font-medium">{result.norm_l2?.toFixed(5) ?? '—'}</span></span>
        <span>L∞: <span className="font-mono font-medium">{result.norm_linf?.toFixed(5) ?? '—'}</span></span>
      </div>
    </div>
  )
}

function NoImage() {
  return (
    <div className="w-56 h-56 bg-gray-100 border rounded flex items-center justify-center text-xs text-gray-400">
      No image
    </div>
  )
}
