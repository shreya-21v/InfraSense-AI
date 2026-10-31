import { BookOpen, Scale, FileText, CheckCircle2 } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'

export function RegulatoryPage() {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex items-center gap-2">
          <BookOpen className="h-6 w-6 text-teal-400" />
          <h1 className="text-2xl font-bold text-white">Regulatory Document Intelligence</h1>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-400 sm:text-sm">
          Regulatory knowledge retrieval across Central Electricity Authority (CEA), Central Electricity Regulatory Commission (CERC), and State ERC tariff and open-access orders.
        </p>
      </header>

      <StatusBanner tone="info" title="Phase 4 Module — Architecture Preview">
        Document intelligence via Retrieval-Augmented Generation (RAG) over official statutory publications is scheduled for Phase 4. InfraSense AI adheres to strict engineering honesty: no citations or legal clearances are synthetically generated.
      </StatusBanner>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 space-y-3">
          <div className="flex items-center gap-2 text-white font-semibold text-sm">
            <Scale className="h-4 w-4 text-teal-400" />
            <span>Target Statutory Corpora</span>
          </div>
          <ul className="space-y-2 text-xs text-slate-300">
            <li className="flex items-start gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-teal-400 shrink-0 mt-0.5" />
              <span>Electricity Act 2003 & CEA Grid Standards (2010 Regulations)</span>
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-teal-400 shrink-0 mt-0.5" />
              <span>State ERC Multi-Year Tariff (MYT) Orders (GERC, MERC, KERC, TNERC)</span>
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-teal-400 shrink-0 mt-0.5" />
              <span>Ministry of Power Green Open Access Rules (2022)</span>
            </li>
          </ul>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 space-y-3">
          <div className="flex items-center gap-2 text-white font-semibold text-sm">
            <FileText className="h-4 w-4 text-cyan-400" />
            <span>Planned RAG Capabilities</span>
          </div>
          <ul className="space-y-2 text-xs text-slate-300">
            <li className="flex items-start gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-cyan-400 shrink-0 mt-0.5" />
              <span>Dense passage vector retrieval with verifiable paragraph citation</span>
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-cyan-400 shrink-0 mt-0.5" />
              <span>HT consumer demand-charge slab verification from gazette PDFs</span>
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-cyan-400 shrink-0 mt-0.5" />
              <span>DISCOM feasibility checklist generation for industrial applicants</span>
            </li>
          </ul>
        </div>
      </div>
    </div>
  )
}
