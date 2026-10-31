import { lazy } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'

const OverviewPage = lazy(() => import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage })))
const NewFacilityPage = lazy(() => import('./pages/NewFacilityPage').then((m) => ({ default: m.NewFacilityPage })))
const FacilityPage = lazy(() => import('./pages/FacilityPage').then((m) => ({ default: m.FacilityPage })))
const AssessmentPage = lazy(() => import('./pages/AssessmentPage').then((m) => ({ default: m.AssessmentPage })))
const MapExplorerPage = lazy(() => import('./pages/MapExplorerPage').then((m) => ({ default: m.MapExplorerPage })))
const GridPage = lazy(() => import('./pages/GridPage').then((m) => ({ default: m.GridPage })))
const HistoryPage = lazy(() => import('./pages/HistoryPage').then((m) => ({ default: m.HistoryPage })))
const RegulatoryPage = lazy(() => import('./pages/RegulatoryPage').then((m) => ({ default: m.RegulatoryPage })))

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/facilities/new" element={<NewFacilityPage />} />
          <Route path="/facilities/:facilityId" element={<FacilityPage />} />
          <Route path="/assessments/:assessmentId" element={<AssessmentPage />} />
          <Route path="/map" element={<MapExplorerPage />} />
          <Route path="/grid" element={<GridPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/regulatory" element={<RegulatoryPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
