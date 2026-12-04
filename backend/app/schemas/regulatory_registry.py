"""Validation models for the offline Phase 9.0 document registry."""

from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DocumentStatus(str, Enum):
    CURRENT_EFFECTIVE = "current_effective"
    FUTURE_EFFECTIVE = "future_effective"
    DRAFT_PROPOSAL = "draft_proposal"
    SUPERSEDED = "superseded"
    REPEALED = "repealed"
    STATUS_UNVERIFIED = "status_unverified"


class AcquisitionStatus(str, Enum):
    ACQUIRED = "acquired"
    NOT_ACQUIRED = "not_acquired"


class ExtractionStatus(str, Enum):
    TEXT_AVAILABLE = "text_available"
    NO_TEXT = "no_text"
    FAILED = "failed"
    NOT_ATTEMPTED = "not_attempted"


class SourceVerificationStatus(str, Enum):
    VERIFIED_OFFICIAL_SOURCE = "verified_official_source"
    VERIFIED_OFFICIAL_GOVERNMENT_MIRROR = "verified_official_government_mirror"
    UNVERIFIED = "unverified"


class RegulatoryDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    document_title: str = Field(min_length=1, max_length=500)
    issuing_authority: str = Field(min_length=1, max_length=200)
    jurisdiction: str = Field(min_length=1, max_length=160)
    document_type: str = Field(min_length=1, max_length=100)
    gazette_reference: str | None = Field(default=None, max_length=200)
    gazette_date: date | None = None
    publication_date: date | None = None
    effective_date: date | None = None
    expiry_or_repeal_date: date | None = None
    amendment_of: list[str] = Field(default_factory=list)
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: list[str] = Field(default_factory=list)
    document_status: DocumentStatus
    official_source_url: str = Field(min_length=8, max_length=2000)
    original_filename: str | None = Field(default=None, min_length=1, max_length=255)
    source_verification_status: SourceVerificationStatus | None = None
    retrieval_date: date | None = None
    acquisition_status: AcquisitionStatus
    file_path: str | None = None
    file_sha256: str | None = None
    acquisition_url: str | None = None
    page_count: int | None = Field(default=None, gt=0)
    document_language: str | None = Field(default=None, max_length=100)
    extraction_status: ExtractionStatus
    verification_notes: str = Field(min_length=1, max_length=3000)
    source_status_basis: str = Field(min_length=1, max_length=1000)
    scope_note: str = Field(min_length=1, max_length=1000)
    attribution_or_license: str = Field(min_length=1, max_length=1000)

    @field_validator(
        "document_title", "issuing_authority", "jurisdiction", "document_type",
        "official_source_url", "original_filename", "verification_notes", "source_status_basis", "scope_note",
        "attribution_or_license", "file_path", "file_sha256", "acquisition_url", "document_language",
        "gazette_reference", mode="before",
    )
    @classmethod
    def trim_nonblank(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("must contain non-whitespace text")
        return value

    @model_validator(mode="after")
    def consistent_record(self) -> "RegulatoryDocument":
        if self.gazette_date and self.publication_date and self.gazette_date != self.publication_date:
            raise ValueError("gazette_date and publication_date must agree when both are present")
        if self.effective_date and self.expiry_or_repeal_date and self.expiry_or_repeal_date < self.effective_date:
            raise ValueError("expiry_or_repeal_date cannot precede effective_date")
        if self.document_status == DocumentStatus.SUPERSEDED and not self.superseded_by:
            raise ValueError("superseded documents require superseded_by references")
        if self.acquisition_status == AcquisitionStatus.ACQUIRED:
            if not all((self.retrieval_date, self.file_path, self.file_sha256, self.page_count, self.document_language)):
                raise ValueError("acquired documents require retrieval date, file, hash, page count, and language")
            if not re.fullmatch(r"[0-9a-f]{64}", self.file_sha256 or ""):
                raise ValueError("file_sha256 must be a lowercase SHA-256 digest")
            if self.extraction_status in {ExtractionStatus.NOT_ATTEMPTED}:
                raise ValueError("acquired documents must have an extraction result")
            if self.file_path and (".." in self.file_path.replace("\\", "/").split("/") or self.file_path.startswith(("/", "\\"))):
                raise ValueError("file_path must be a safe relative corpus path")
        else:
            if any((self.file_path, self.file_sha256, self.page_count, self.retrieval_date)):
                raise ValueError("not_acquired records cannot claim downloaded file metadata")
            if self.extraction_status != ExtractionStatus.NOT_ATTEMPTED:
                raise ValueError("not_acquired records must use not_attempted extraction status")
        return self


class RegulatoryRegistry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registry_version: str = Field(min_length=1, max_length=40)
    verification_as_of: date
    documents: list[RegulatoryDocument] = Field(min_length=1)

    @field_validator("registry_version", mode="before")
    @classmethod
    def trim_version(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("registry_version must not be blank")
        return value

    @model_validator(mode="after")
    def references_and_hashes(self) -> "RegulatoryRegistry":
        if self.verification_as_of > date.today():
            raise ValueError("verification_as_of cannot be in the future")
        by_id = {document.document_id: document for document in self.documents}
        if len(by_id) != len(self.documents):
            raise ValueError("document_id values must be unique")
        acquired_hashes: dict[str, str] = {}
        for document in self.documents:
            if document.retrieval_date and document.retrieval_date > self.verification_as_of:
                raise ValueError(f"{document.document_id} retrieval_date is after verification_as_of")
            if document.document_status == DocumentStatus.FUTURE_EFFECTIVE:
                if document.effective_date is None or document.effective_date <= self.verification_as_of:
                    raise ValueError(f"{document.document_id} future_effective requires a date after verification_as_of")
            if document.document_status == DocumentStatus.CURRENT_EFFECTIVE:
                if document.effective_date and document.effective_date > self.verification_as_of:
                    raise ValueError(f"{document.document_id} has a future effective date but is marked current_effective")
            for relation in (*document.amendment_of, *document.supersedes, *document.superseded_by):
                if relation not in by_id:
                    raise ValueError(f"{document.document_id} references unknown document {relation}")
                if relation == document.document_id:
                    raise ValueError("a document cannot reference itself")
            if document.acquisition_status == AcquisitionStatus.ACQUIRED:
                if document.file_sha256 in acquired_hashes:
                    raise ValueError(
                        f"duplicate acquired PDF hash shared by {acquired_hashes[document.file_sha256]} and {document.document_id}"
                    )
                acquired_hashes[document.file_sha256 or ""] = document.document_id
        return self
