import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { RegulatoryPage } from './RegulatoryPage'
import { getRegulatoryDiscoveryStatus, searchRegulatoryClauses } from '../services/api'
import type { RegulatoryClauseSearchResponse, RegulatoryDiscoveryStatus } from '../types'

vi.mock('../services/api', () => ({
  getRegulatoryDiscoveryStatus: vi.fn(),
  searchRegulatoryClauses: vi.fn(),
}))

afterEach(() => { cleanup(); vi.resetAllMocks() })

const status: RegulatoryDiscoveryStatus = {
  status: 'no_eligible_documents',
  registry_document_count: 31,
  acquired_document_count: 13,
  searchable_document_count: 0,
  searchable_clause_count: 0,
  excluded_source_counts: { 'eligibility:extraction_incomplete': 5, 'eligibility:excluded_mixed_compilation': 1 },
  source_status_warnings: ['The mixed PIB compilation is excluded from search.'],
  disclaimer: 'Exploratory document discovery — not a legal applicability determination.',
}

function resultResponse(): RegulatoryClauseSearchResponse {
  return {
    query: 'green energy',
    status: 'results_found',
    disclaimer: 'Exploratory document discovery — not a legal applicability determination.',
    searchable_document_count: 1,
    searchable_clause_count: 1,
    source_status_warnings: [],
    excluded_source_counts: {},
    results: [{
      label: 'Exploratory document discovery — not a legal applicability determination.',
      document_id: 'sample-document',
      document_title: 'Sample Regulation',
      issuing_authority: 'Sample ERC',
      instrument_type: 'regulation',
      document_status: 'current_effective',
      source_status_basis: 'Official publication verified for test fixture.',
      clause_id: 'sample-document:section:1-1:stable-id',
      clause_heading: 'Green energy supply',
      clause_number: 'Section 1',
      excerpt: 'Green energy supply applies to an eligible consumer.',
      page_start: 4,
      page_end: 4,
      source_page_numbers: [4],
      retrieval_eligibility: 'retrieval_ready',
      extraction_status: 'identified',
      extraction_confidence: 'high',
      relevance_score: 1012,
      relevance_explanation: 'Exact contiguous phrase match; ranked ahead of keyword-only matches.',
      official_source_url: 'https://example.gov.in/regulation.pdf',
      source_pdf_path: 'source_pdfs/sample.pdf',
      source_pdf_sha256: 'a'.repeat(64),
    }],
  }
}

describe('RegulatoryPage exploratory discovery', () => {
  it('shows empty eligible corpus and research-only warning without a compliance badge', async () => {
    vi.mocked(getRegulatoryDiscoveryStatus).mockResolvedValue(status)
    render(<RegulatoryPage />)
    expect(await screen.findByText(/0 searchable documents · 0 searchable clauses/i)).toBeTruthy()
    expect(screen.getByText(/not a legal applicability determination/i)).toBeTruthy()
    expect(screen.getByText('The mixed PIB compilation is excluded from search.')).toBeTruthy()
    expect(document.querySelector('.text-emerald-300')).toBeNull()
    expect(document.querySelector('[aria-label="compliant"]')).toBeNull()
  })

  it('shows source, clause, page and extraction details for exploratory results', async () => {
    vi.mocked(getRegulatoryDiscoveryStatus).mockResolvedValue({
      ...status, status: 'available', searchable_document_count: 1, searchable_clause_count: 1,
      source_status_warnings: [], excluded_source_counts: {},
    })
    vi.mocked(searchRegulatoryClauses).mockResolvedValue(resultResponse())
    render(<RegulatoryPage />)
    fireEvent.change(screen.getByLabelText('Search regulatory text'), { target: { value: 'green energy' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByText('Sample Regulation')).toBeTruthy()
    expect(screen.getByText(/PDF page 4/i)).toBeTruthy()
    expect(screen.getByText(/Clause ID: sample-document:section:1-1:stable-id/i)).toBeTruthy()
    expect(screen.getByText('Green energy supply applies to an eligible consumer.')).toBeTruthy()
    expect(screen.getByRole('link', { name: /open official source/i }).getAttribute('href')).toBe('https://example.gov.in/regulation.pdf')
  })
})
