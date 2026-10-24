import { StatusBanner } from '../components/StatusBanner'

export function RegulatoryPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h2 className="text-2xl font-semibold text-white">Regulatory document intelligence</h2>
      <StatusBanner
        tone="info"
        title="Not implemented in Phase 1"
        children="Retrieval-augmented generation over official documents is Phase 4. This page is a labelled placeholder so navigation is honest, not a fake legal-clearance tool. No citations are generated."
      />
    </div>
  )
}
