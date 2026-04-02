import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout.tsx'
import ModelLibrary from './pages/ModelLibrary.tsx'
import NewRun from './pages/NewRun.tsx'
import RunDetail from './pages/RunDetail.tsx'
import ResultExplorer from './pages/ResultExplorer.tsx'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          {/* Default redirect */}
          <Route index element={<Navigate to="/models" replace />} />

          {/* Model library */}
          <Route path="models" element={<ModelLibrary />} />

          {/* New run wizard */}
          <Route path="runs/new" element={<NewRun />} />

          {/* Run detail / live progress */}
          <Route path="runs/:runId" element={<RunDetail />} />

          {/* Result explorer (per result) */}
          <Route path="results/:resultId" element={<ResultExplorer />} />

          {/* 404 fallback */}
          <Route path="*" element={<Navigate to="/models" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
