"""Typed responses for exploratory regulatory clause discovery."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


DISCOVERY_LABEL = "Exploratory document discovery — not a legal applicability determination."


class RegulatorySearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: Literal["Exploratory document discovery — not a legal applicability determination."] = DISCOVERY_LABEL
    document_id: str
    document_title: str
    issuing_authority: str
    instrument_type: str
    document_status: str
    source_status_basis: str
    clause_id: str
    clause_heading: str | None = None
    clause_number: str | None = None
    excerpt: str
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    source_page_numbers: list[int] = Field(min_length=1)
    retrieval_eligibility: str
    extraction_status: str
    extraction_confidence: str | None = None
    relevance_score: int = Field(ge=0)
    relevance_explanation: str
    official_source_url: str
    source_pdf_path: str
    source_pdf_sha256: str


class RegulatorySearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    status: Literal["results_found", "no_matches", "no_eligible_documents", "corpus_unavailable"]
    disclaimer: Literal["Exploratory document discovery — not a legal applicability determination."] = DISCOVERY_LABEL
    searchable_document_count: int = Field(ge=0)
    searchable_clause_count: int = Field(ge=0)
    results: list[RegulatorySearchResult]
    source_status_warnings: list[str]
    excluded_source_counts: dict[str, int]


class RegulatoryDiscoveryStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["available", "no_eligible_documents", "corpus_unavailable"]
    registry_document_count: int = Field(ge=0)
    acquired_document_count: int = Field(ge=0)
    searchable_document_count: int = Field(ge=0)
    searchable_clause_count: int = Field(ge=0)
    excluded_source_counts: dict[str, int]
    source_status_warnings: list[str]
    disclaimer: Literal["Exploratory document discovery — not a legal applicability determination."] = DISCOVERY_LABEL
