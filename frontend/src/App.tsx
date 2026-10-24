import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { AssessmentPage } from './pages/AssessmentPage'
import { FacilityPage } from './pages/FacilityPage'
import { GridPage } from './pages/GridPage'
import { HistoryPage } from './pages/HistoryPage'
import { MapExplorerPage } from './pages/MapExplorerPage'
import { NewFacilityPage } from './pages/NewFacilityPage'
import { OverviewPage } from './pages/OverviewPage'
import { RegulatoryPage } from './pages/RegulatoryPage'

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
