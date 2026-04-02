import { useState } from 'react'

interface HeatmapRendererProps {
  url: string
  zoom?: number
  normL2?: number
  normLinf?: number
}

type Colormap = 'viridis' | 'hot' | 'RdYlGn'

const COLORMAP_LABELS: Record<Colormap, string> = {
  viridis: 'Viridis',
  hot: 'Hot',
  RdYlGn: 'RdYlGn',
}

// Colormap gradient previews (CSS linear-gradient approximations)
const COLORMAP_GRADIENTS: Record<Colormap, string> = {
  viridis: 'linear-gradient(to right, #440154, #31688e, #35b779, #fde725)',
  hot: 'linear-gradient(to right, #000000, #ff0000, #ffff00, #ffffff)',
  RdYlGn: 'linear-gradient(to right, #d73027, #fee08b, #1a9850)',
}

export default function HeatmapRenderer({
  url,
  zoom = 1,
  normL2,
  normLinf,
}: HeatmapRendererProps) {
  const [colormap, setColormap] = useState<Colormap>('viridis')

  // The backend always generates a viridis PNG. We display it directly and
  // overlay a CSS filter hint to communicate colormap selection to the user.
  // A full per-pixel colormap transform would require canvas manipulation.

  const filterStyle: Record<Colormap, React.CSSProperties> = {
    viridis: {},
    hot: { filter: 'saturate(2) hue-rotate(200deg)' },
    RdYlGn: { filter: 'saturate(1.5) hue-rotate(90deg)' },
  }

  return (
    <div className="space-y-2">
      {/* Colormap selector */}
      <div className="flex items-center gap-2 text-xs">
        <span className="text-gray-500">Colormap:</span>
        <div className="flex gap-1">
          {(Object.keys(COLORMAP_LABELS) as Colormap[]).map(cm => (
            <button
              key={cm}
              type="button"
              title={COLORMAP_LABELS[cm]}
              onClick={() => setColormap(cm)}
              className={`px-2 py-0.5 rounded text-xs border transition-colors ${
                colormap === cm
                  ? 'border-blue-500 text-blue-700 bg-blue-50'
                  : 'border-gray-200 text-gray-600 hover:border-gray-300'
              }`}
            >
              {cm}
            </button>
          ))}
        </div>
      </div>

      {/* Gradient preview bar */}
      <div
        className="h-2 rounded"
        style={{ background: COLORMAP_GRADIENTS[colormap], width: 224 * zoom, maxWidth: '100%' }}
      />
      <div className="flex justify-between text-xs text-gray-400" style={{ width: 224 * zoom, maxWidth: '100%' }}>
        <span>0 (no change)</span>
        <span>1 (max)</span>
      </div>

      {/* Heatmap image */}
      <div
        className="overflow-hidden border rounded"
        style={{ width: 224 * zoom, height: 224 * zoom, maxWidth: '100%' }}
      >
        <img
          src={url}
          alt="Perturbation heatmap"
          className="object-contain w-full h-full"
          style={{
            ...filterStyle[colormap],
            imageRendering: zoom > 2 ? 'pixelated' : 'auto',
          }}
        />
      </div>

      {/* Stats */}
      <div className="text-xs text-gray-500 space-y-0.5">
        {normL2 !== undefined && (
          <div>L2 magnitude: <span className="font-mono font-medium">{normL2.toFixed(5)}</span></div>
        )}
        {normLinf !== undefined && (
          <div>L∞ magnitude: <span className="font-mono font-medium">{normLinf.toFixed(5)}</span></div>
        )}
      </div>
    </div>
  )
}
