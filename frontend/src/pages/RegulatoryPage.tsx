import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { BookOpen, ExternalLink, FileText, Search } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { getRegulatoryDiscoveryStatus, searchRegulatoryClauses } from '../services/api'
import type { RegulatoryClauseSearchResponse, RegulatoryDiscoveryStatus } from '../types'

const DISCLAIMER = 'Exploratory document discovery — not a legal applicability determination.'

export function RegulatoryPage() {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<RegulatoryDiscoveryStatus | null>(null)
  const [result, setResult] = useState<RegulatoryClauseSearchResponse | null>(null)
  const [loadingStatus, setLoadingStatus] = useState(true)
  const [searching, setSearching] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    getRegulatoryDiscoveryStatus()
      .then((response) => { if (active) setStatus(response) })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'Regulatory corpus status is unavailable.')
      })
      .finally(() => { if (active) setLoadingStatus(false) })
    return () => { active = false }
  }, [])

  async function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const cleaned = query.trim()
    if (!cleaned) return
    setSearching(true)
    setError(null)
    try {
      setResult(await searchRegulatoryClauses(cleaned))
    } catch (reason) {
      setResult(null)
      setError(reason instanceof Error ? reason.message : 'Regulatory search is unavailable.')
    } finally {
      setSearching(false)
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex items-center gap-2">
          <BookOpen className="h-6 w-6 text-teal-400" />
          <h1 className="text-2xl font-bold text-white">Regulatory Clause Discovery</h1>
        </div>
        <p className="mt-2 text-sm leading-relaxed text-slate-300">
          Search locally acquired, verified English regulatory text for clauses to review in their original source.
          Search is deterministic and keyword based; it does not assess your facility or interpret legal effect.
        </p>
      </header>

      <StatusBanner tone="warn" title="Research discovery only">
        {DISCLAIMER} This is not legal advice, a compliance check, an approval requirement, or a replacement for the original Gazette notification. Confirm the source and its current legal status with the issuing authority or a qualified professional.
      </StatusBanner>

      <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/50 p-5" aria-label="Regulatory clause search">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-white">Search eligible documents</h2>
          <p className="text-xs text-slate-400" aria-live="polite">
            {loadingStatus ? 'Checking local corpus…' : status
              ? `${status.searchable_document_count} searchable documents · ${status.searchable_clause_count} searchable clauses`
              : 'Corpus coverage unavailable'}
          </p>
        </div>
        <form className="flex flex-col gap-3 sm:flex-row" onSubmit={submitSearch}>
          <label className="sr-only" htmlFor="regulatory-query">Search regulatory text</label>
          <input
            id="regulatory-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            maxLength={500}
            placeholder="Search an exact phrase or multiple terms"
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-teal-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={!query.trim() || searching}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Search className="h-4 w-4" />
            {searching ? 'Searching…' : 'Search'}
          </button>
        </form>
        <p className="text-xs text-slate-400">All query terms must occur in a clause. Exact contiguous phrases rank first. Maximum 500 characters and 50 results.</p>
      </section>

      {status?.source_status_warnings.map((warning) => (
        <StatusBanner key={warning} tone="info" title="Corpus coverage note">{warning}</StatusBanner>
      ))}
      {error ? <StatusBanner tone="error" title="Search unavailable">{error}</StatusBanner> : null}

      {result ? (
        <section className="space-y-4" aria-label="Search results">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-lg font-semibold text-white">Results for “{result.query}”</h2>
            <p className="text-xs text-slate-400">{result.results.length} results · {result.searchable_document_count} eligible documents</p>
          </div>
          {result.status === 'no_eligible_documents' ? (
            <StatusBanner tone="info" title="No documents qualify for search">The corpus is present, but no source currently passes every active retrieval, source-status, extraction, and clean-English check. No clauses were searched.</StatusBanner>
          ) : null}
          {result.status === 'no_matches' ? (
            <StatusBanner tone="info" title="No matching clauses">No eligible clause contains all the requested terms.</StatusBanner>
          ) : null}
          {result.status === 'corpus_unavailable' ? (
            <StatusBanner tone="warn" title="Corpus unavailable">The local registry or extraction manifest could not be read. Search was not performed.</StatusBanner>
          ) : null}
          {result.results.map((item) => (
            <article key={item.clause_id} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-teal-300">{item.issuing_authority} · {item.instrument_type}</p>
                  <h3 className="mt-1 text-base font-semibold text-white">{item.document_title}</h3>
                  <p className="mt-1 text-xs text-slate-400">{item.clause_number ? `${item.clause_number} · ` : ''}{item.clause_heading ?? 'Clause text'} · PDF page{item.page_start === item.page_end ? '' : 's'} {item.page_start}{item.page_end === item.page_start ? '' : `–${item.page_end}`}</p>
                </div>
                <FileText className="mt-1 h-5 w-5 shrink-0 text-slate-500" />
              </div>
              <blockquote className="border-l-2 border-slate-600 pl-3 text-sm leading-relaxed text-slate-200">{item.excerpt}</blockquote>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
                <span>Source status: {item.document_status}</span>
                <span>Retrieval: {item.retrieval_eligibility}</span>
                <span>Extraction: {item.extraction_status}{item.extraction_confidence ? ` · ${item.extraction_confidence} confidence` : ''}</span>
                <span>Clause ID: {item.clause_id}</span>
              </div>
              <p className="text-xs text-slate-400">{item.relevance_explanation} {item.source_status_basis}</p>
              <a className="inline-flex items-center gap-1 text-xs font-medium text-cyan-300 hover:text-cyan-200" href={item.official_source_url} target="_blank" rel="noreferrer">
                Open official source <ExternalLink className="h-3 w-3" />
              </a>
              <p className="break-all text-[11px] text-slate-500">Source PDF: {item.source_pdf_path} · SHA-256: {item.source_pdf_sha256}</p>
              <p className="text-[11px] text-amber-300">{item.label}</p>
            </article>
          ))}
        </section>
      ) : null}
    </div>
  )
}
