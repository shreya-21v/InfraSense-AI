"""Render a professional engineering PDF from a persisted FeasibilityReport v1.1."""

from __future__ import annotations

import io
import json
import math
from pathlib import Path
import re
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, StyleSheet1
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    KeepTogether,
    LongTable,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.config import get_settings
from app.schemas.report import FeasibilityReport, ReportEvidence, ReportFinding, ReportSection

_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_FONT_REGULAR = "DejaVuSans"
_FONT_BOLD = "DejaVuSans-Bold"
_FONT_MONO = "DejaVuSansMono"
_FONT_DEVANAGARI = "NotoSansDevanagari"
_FONT_KANNADA = "NotoSansKannada"
_FONT_TAMIL = "NotoSansTamil"
_FONT_TELUGU = "NotoSansTelugu"

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_DEVANAGARI_RE = re.compile(r"([\u0900-\u097f\u200c\u200d]+)")
_KANNADA_RE = re.compile(r"([\u0c80-\u0cff\u200c\u200d]+)")
_TAMIL_RE = re.compile(r"([\u0b80-\u0bff\u200c\u200d]+)")
_TELUGU_RE = re.compile(r"([\u0c00-\u0c7f\u200c\u200d]+)")
_UNSUPPORTED_SCRIPT_RE = re.compile(r"([\u0980-\u0aff\u0b00-\u0b7f\u0d00-\u0d7f]+)")

_COLOR_NAVY = colors.HexColor("#1E293B")
_COLOR_SLATE = colors.HexColor("#334155")
_COLOR_MUTED = colors.HexColor("#64748B")
_COLOR_TEXT = colors.HexColor("#0F172A")
_COLOR_BORDER = colors.HexColor("#CBD5E1")
_COLOR_SURFACE = colors.HexColor("#F8FAFC")
_COLOR_SURFACE_ALT = colors.HexColor("#F1F5F9")
_COLOR_TEAL_BG = colors.HexColor("#F0FDFA")
_COLOR_TEAL_FG = colors.HexColor("#0F766E")
_COLOR_AMBER_BG = colors.HexColor("#FFFBEB")
_COLOR_AMBER_BORDER = colors.HexColor("#D97706")
_COLOR_AMBER_FG = colors.HexColor("#92400E")
_COLOR_RED_BG = colors.HexColor("#FEF2F2")
_COLOR_RED_BORDER = colors.HexColor("#DC2626")
_COLOR_RED_FG = colors.HexColor("#991B1B")

_MAX_CELL_TEXT_CHARS = 1800

PDF_SECTION_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {"number": 1, "title": "Executive Summary", "section_id": "executive_summary", "json_section_ids": ("executive_summary",)},
    {"number": 2, "title": "Facility Profile", "section_id": "facility_profile", "json_section_ids": ("facility_profile",)},
    {"number": 3, "title": "Energy Assessment", "section_id": "energy_demand", "json_section_ids": ("energy_demand",)},
    {"number": 4, "title": "Registered Grid Infrastructure", "section_id": "grid_evidence_screening", "json_section_ids": ("grid_evidence_screening",), "content_scope": "registered-asset findings and observations"},
    {"number": 5, "title": "Grid Evidence Screening", "section_id": "grid_evidence_screening", "json_section_ids": ("grid_evidence_screening",), "content_scope": "screening and non-asset findings"},
    {"number": 6, "title": "Land Context", "section_id": "land_context", "json_section_ids": ("land_context",)},
    {"number": 7, "title": "Regional Electricity Context", "section_id": "regional_electricity_context", "json_section_ids": ("regional_electricity_context",)},
    {"number": 8, "title": "Geographic Infrastructure and Technical Gaps", "section_id": "geographic_infrastructure", "json_section_ids": ("geographic_infrastructure", "technical_gaps_and_risks"), "content_scope": "saved OSM evidence and aggregated technical gaps"},
    {"number": 9, "title": "Regulatory Assessment", "section_id": "regulatory_intelligence", "json_section_ids": ("regulatory_intelligence",)},
    {"number": 10, "title": "Infrastructure Cost Estimation", "section_id": "infrastructure_cost_estimation", "json_section_ids": ("infrastructure_cost_estimation",)},
    {"number": 11, "title": "Renewable Energy Screening", "section_id": "renewable_energy_screening", "json_section_ids": ("renewable_energy_screening",)},
    {"number": 12, "title": "Recommended Next Actions", "section_id": "recommended_next_actions", "json_section_ids": ("recommended_next_actions",)},
    {"number": 13, "title": "Evidence and Data Sources", "section_id": "evidence_source_register", "json_section_ids": ("evidence_source_register",)},
    {"number": 14, "title": "Methodology and Limitations", "section_id": "methodology_and_limitations", "json_section_ids": ("methodology_and_limitations",)},
)

_LAND_STATUS_LABELS: dict[str, str] = {
    "evaluated": "Evaluated",
    "no_feature_found": "No mapped feature",
    "data_unavailable": "Unavailable",
    "lookup_failed": "Failed",
    "inconclusive": "Inconclusive",
}


def _register_fonts() -> None:
    """Register bundled open-license DejaVu Unicode TTF fonts idempotently."""
    registered = set(pdfmetrics.getRegisteredFontNames())
    font_files = (
        (_FONT_REGULAR, _FONTS_DIR / "DejaVuSans.ttf"),
        (_FONT_BOLD, _FONTS_DIR / "DejaVuSans-Bold.ttf"),
        (_FONT_MONO, _FONTS_DIR / "DejaVuSansMono.ttf"),
        (_FONT_DEVANAGARI, _FONTS_DIR / "NotoSansDevanagari-Regular.ttf"),
        (_FONT_KANNADA, _FONTS_DIR / "NotoSansKannada-Regular.ttf"),
        (_FONT_TAMIL, _FONTS_DIR / "NotoSansTamil-Regular.ttf"),
        (_FONT_TELUGU, _FONTS_DIR / "NotoSansTelugu-Regular.ttf"),
    )
    for font_name, font_path in font_files:
        if font_name in registered:
            continue
        if not font_path.is_file():
            raise FileNotFoundError(f"Bundled PDF font file is missing: {font_path}")
        pdfmetrics.registerFont(TTFont(font_name, str(font_path)))

    pdfmetrics.registerFontFamily(
        _FONT_REGULAR,
        normal=_FONT_REGULAR,
        bold=_FONT_BOLD,
        italic=_FONT_REGULAR,
        boldItalic=_FONT_BOLD,
    )


class _NumberedCanvas(canvas.Canvas):
    """Two-pass ReportLab canvas that writes accurate 'Page X of Y' footers."""

    def __init__(self, *args: Any, determination: str = "", **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._determination = determination

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_page_footer(self, total_pages: int) -> None:
        page_width, _ = A4
        margin_x = 18 * mm
        footer_y = 11 * mm

        self.saveState()
        self.setStrokeColor(_COLOR_BORDER)
        self.setLineWidth(0.5)
        self.line(margin_x, footer_y + 4.5 * mm, page_width - margin_x, footer_y + 4.5 * mm)

        self.setFont(_FONT_REGULAR, 7.5)
        self.setFillColor(_COLOR_MUTED)
        self.drawString(margin_x, footer_y, self._determination)
        self.drawRightString(
            page_width - margin_x,
            footer_y,
            f"Page {self._pageNumber} of {total_pages}",
        )
        self.restoreState()


def _build_styles() -> StyleSheet1:
    styles = StyleSheet1()
    styles.add(ParagraphStyle(
        name="CoverBrand",
        fontName=_FONT_BOLD,
        fontSize=11,
        leading=14,
        textColor=_COLOR_TEAL_FG,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="CoverTitle",
        fontName=_FONT_BOLD,
        fontSize=21,
        leading=26,
        textColor=_COLOR_NAVY,
        spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="CoverSubtitle",
        fontName=_FONT_REGULAR,
        fontSize=11,
        leading=15,
        textColor=_COLOR_SLATE,
        spaceAfter=10,
    ))
    styles.add(ParagraphStyle(
        name="SectionHeading",
        fontName=_FONT_BOLD,
        fontSize=13,
        leading=17,
        textColor=_COLOR_NAVY,
        spaceBefore=12,
        spaceAfter=4,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="SubHeading",
        fontName=_FONT_BOLD,
        fontSize=10,
        leading=14,
        textColor=_COLOR_SLATE,
        spaceBefore=8,
        spaceAfter=3,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="TableSubHeading",
        fontName=_FONT_BOLD,
        fontSize=10,
        leading=14,
        textColor=_COLOR_SLATE,
        spaceBefore=8,
        spaceAfter=3,
        keepWithNext=False,
    ))
    styles.add(ParagraphStyle(
        name="Body",
        fontName=_FONT_REGULAR,
        fontSize=8.8,
        leading=12.5,
        textColor=_COLOR_TEXT,
        spaceAfter=4,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="BodyMuted",
        fontName=_FONT_REGULAR,
        fontSize=8.2,
        leading=11.5,
        textColor=_COLOR_MUTED,
        spaceAfter=4,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="BulletItem",
        fontName=_FONT_REGULAR,
        fontSize=8.2,
        leading=11.2,
        leftIndent=10,
        firstLineIndent=-7,
        textColor=_COLOR_TEXT,
        spaceAfter=1.5,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="TableHeader",
        fontName=_FONT_BOLD,
        fontSize=8.0,
        leading=10.5,
        textColor=colors.white,
        alignment=TA_LEFT,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="TableCell",
        fontName=_FONT_REGULAR,
        fontSize=7.8,
        leading=10.5,
        textColor=_COLOR_TEXT,
        alignment=TA_LEFT,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="TableCellBold",
        fontName=_FONT_BOLD,
        fontSize=7.8,
        leading=10.5,
        textColor=_COLOR_NAVY,
        alignment=TA_LEFT,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="Mono",
        fontName=_FONT_MONO,
        fontSize=7.4,
        leading=10.2,
        textColor=_COLOR_TEXT,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="CalloutTitle",
        fontName=_FONT_BOLD,
        fontSize=9.2,
        leading=12.5,
        textColor=_COLOR_AMBER_FG,
        spaceAfter=2,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="CalloutBody",
        fontName=_FONT_REGULAR,
        fontSize=8.6,
        leading=12.0,
        textColor=_COLOR_TEXT,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="WarningTitle",
        fontName=_FONT_BOLD,
        fontSize=9.2,
        leading=12.5,
        textColor=_COLOR_RED_FG,
        spaceAfter=2,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="StatusLabel",
        fontName=_FONT_BOLD,
        fontSize=8.0,
        leading=10.5,
        textColor=_COLOR_SLATE,
        alignment=TA_RIGHT,
    ))
    styles.add(ParagraphStyle(
        name="KpiLabel",
        fontName=_FONT_REGULAR,
        fontSize=7.5,
        leading=10.0,
        textColor=_COLOR_MUTED,
        alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="KpiValue",
        fontName=_FONT_BOLD,
        fontSize=9.5,
        leading=12.5,
        textColor=_COLOR_NAVY,
        alignment=TA_CENTER,
        splitLongWords=1,
    ))
    return styles


def render_feasibility_report_pdf(report: FeasibilityReport) -> bytes:
    """Render an in-memory A4 PDF strictly from a persisted FeasibilityReport v1.1."""
    if not isinstance(report, FeasibilityReport):
        raise TypeError("render_feasibility_report_pdf requires a FeasibilityReport instance.")

    _register_fonts()
    styles = _build_styles()
    osm_appendix_limit = get_settings().report_pdf_osm_appendix_limit

    buffer = io.BytesIO()
    page_width, page_height = A4
    margin_x = 18 * mm
    usable_width = page_width - 2 * margin_x

    short_id = report.assessment_id[:8] if len(report.assessment_id) > 8 else report.assessment_id

    def _draw_cover_page(canv: canvas.Canvas, _doc: BaseDocTemplate) -> None:
        canv.saveState()
        canv.setFillColor(_COLOR_NAVY)
        canv.rect(0, page_height - 10 * mm, page_width, 10 * mm, fill=1, stroke=0)
        canv.setFillColor(_COLOR_TEAL_FG)
        canv.rect(0, page_height - 11.5 * mm, page_width, 1.5 * mm, fill=1, stroke=0)
        canv.restoreState()

    def _draw_body_page(canv: canvas.Canvas, _doc: BaseDocTemplate) -> None:
        canv.saveState()
        header_y = page_height - 13 * mm
        canv.setFont(_FONT_BOLD, 8.0)
        canv.setFillColor(_COLOR_NAVY)
        canv.drawString(margin_x, header_y, "InfraSense AI — Preliminary Site Feasibility Report")
        canv.setFont(_FONT_REGULAR, 7.5)
        canv.setFillColor(_COLOR_MUTED)
        canv.drawRightString(
            page_width - margin_x,
            header_y,
            f"Assessment {short_id}  |  Schema v{report.report_schema_version}",
        )
        canv.setStrokeColor(_COLOR_BORDER)
        canv.setLineWidth(0.5)
        canv.line(margin_x, header_y - 2.5 * mm, page_width - margin_x, header_y - 2.5 * mm)
        canv.restoreState()

    cover_frame = Frame(
        margin_x,
        19 * mm,
        usable_width,
        page_height - 36 * mm,
        id="cover_frame",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    body_frame = Frame(
        margin_x,
        19 * mm,
        usable_width,
        page_height - 38 * mm,
        id="body_frame",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )

    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=19 * mm,
        bottomMargin=19 * mm,
        title=f"InfraSense AI Feasibility Report — {report.assessment_id}",
        author="InfraSense AI",
        subject="Preliminary Site Feasibility Report (Snapshot-Only)",
    )
    doc.addPageTemplates([
        PageTemplate(id="Cover", frames=[cover_frame], onPage=_draw_cover_page),
        PageTemplate(id="Body", frames=[body_frame], onPage=_draw_body_page),
    ])

    sections_by_id = {section.section_id: section for section in report.sections}
    evidence_by_id = {item.evidence_id: item for item in report.evidence_register}
    osm_in_register = [item for item in report.evidence_register if item.evidence_id.startswith("osm:")]
    non_osm_evidence = [item for item in report.evidence_register if not item.evidence_id.startswith("osm:")]
    osm_appendix_records = osm_in_register[:osm_appendix_limit]
    total_saved_osm = report.osm_evidence_summary.total_records
    pdf_osm_included = len(osm_appendix_records)
    pdf_osm_omitted = max(0, total_saved_osm - pdf_osm_included)

    story: list[Any] = []

    # 0. Cover page and report metadata
    story.extend(
        _build_cover_page(
            report=report,
            sections_by_id=sections_by_id,
            styles=styles,
            usable_width=usable_width,
            pdf_osm_included=pdf_osm_included,
            pdf_osm_omitted=pdf_osm_omitted,
        )
    )
    story.append(NextPageTemplate("Body"))
    story.append(PageBreak())

    # 1. Executive summary
    story.extend(
        _build_executive_summary_section(
            report=report,
            section=sections_by_id.get("executive_summary"),
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 2. Facility profile
    story.extend(
        _build_facility_profile_section(
            report=report,
            section=sections_by_id.get("facility_profile"),
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 3. Energy assessment
    story.extend(
        _build_energy_section(
            section=sections_by_id.get("energy_demand"),
            evidence_by_id=evidence_by_id,
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 4. Grid infrastructure
    story.extend(
        _build_grid_infrastructure_section(
            section=sections_by_id.get("grid_evidence_screening"),
            evidence_by_id=evidence_by_id,
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 5. Grid evidence screening
    story.extend(
        _build_grid_screening_section(
            section=sections_by_id.get("grid_evidence_screening"),
            evidence_by_id=evidence_by_id,
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 6. Land context
    story.extend(
        _build_land_context_section(
            section=sections_by_id.get("land_context"),
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 7. Regional electricity context
    story.extend(
        _build_cea_section(
            section=sections_by_id.get("regional_electricity_context"),
            evidence_by_id=evidence_by_id,
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 8. Infrastructure evidence
    story.extend(
        _build_infrastructure_evidence_section(
            report=report,
            section=sections_by_id.get("geographic_infrastructure"),
            gaps_section=sections_by_id.get("technical_gaps_and_risks"),
            styles=styles,
            usable_width=usable_width,
            pdf_osm_included=pdf_osm_included,
            pdf_osm_omitted=pdf_osm_omitted,
        )
    )

    # 9. Regulatory assessment
    story.extend(
        _build_regulatory_section(
            section=sections_by_id.get("regulatory_intelligence"),
            styles=styles,
            usable_width=usable_width,
        )
    )

    story.extend(_build_phase8_section(
        title="10. Infrastructure Cost Estimation",
        section=sections_by_id.get("infrastructure_cost_estimation"),
        details=report.infrastructure_cost, kind="cost", styles=styles, usable_width=usable_width,
    ))
    story.extend(_build_phase8_section(
        title="11. Renewable Energy Screening",
        section=sections_by_id.get("renewable_energy_screening"),
        details=report.renewable_assessment, kind="renewable", styles=styles, usable_width=usable_width,
    ))

    # 10. Recommended next actions
    story.extend(
        _build_actions_section(
            report=report,
            section=sections_by_id.get("recommended_next_actions"),
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 11. Evidence and data sources
    story.extend(
        _build_evidence_register_section(
            report=report,
            section=sections_by_id.get("evidence_source_register"),
            non_osm_evidence=non_osm_evidence,
            osm_appendix_records=osm_appendix_records,
            osm_appendix_limit=osm_appendix_limit,
            pdf_osm_omitted=pdf_osm_omitted,
            styles=styles,
            usable_width=usable_width,
        )
    )

    # 12. Methodology and limitations
    story.extend(
        _build_methodology_section(
            report=report,
            section=sections_by_id.get("methodology_and_limitations"),
            styles=styles,
            usable_width=usable_width,
        )
    )

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
            *args, determination=report.determination, **kwargs
        ),
    )
    return buffer.getvalue()


def _build_cover_page(
    *,
    report: FeasibilityReport,
    sections_by_id: dict[str, ReportSection],
    styles: StyleSheet1,
    usable_width: float,
    pdf_osm_included: int,
    pdf_osm_omitted: int,
) -> list[Any]:
    elements: list[Any] = []
    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph("INFRASENSE AI", styles["CoverBrand"]))
    elements.append(Paragraph("Preliminary Site Feasibility Report", styles["CoverTitle"]))

    profile = report.facility_profile.profile
    if profile and profile.name:
        location_parts = [part for part in (profile.city, profile.state, profile.country) if part]
        subtitle = profile.name + (f" — {', '.join(location_parts)}" if location_parts else "")
    else:
        subtitle = "Facility profile snapshot not recorded"
    elements.append(_p(subtitle, styles["CoverSubtitle"]))
    elements.append(Spacer(1, 3 * mm))

    # Mandatory determination banner using exact report.determination
    elements.append(
        _callout_box(
            title="Preliminary Determination Notice",
            body=report.determination,
            styles=styles,
            usable_width=usable_width,
            tone="amber",
        )
    )
    elements.append(Spacer(1, 5 * mm))

    if report.report_quality.conflicting_evidence_id_count > 0:
        conflict_ids = ", ".join(report.report_quality.conflicting_evidence_ids[:10])
        elements.append(
            _callout_box(
                title=f"Report Quality Notice — {report.report_quality.conflicting_evidence_id_count} Conflicting Evidence ID Group(s)",
                body=(
                    "Materially different saved records shared the same evidence ID and were retained separately "
                    f"for review: {conflict_ids or 'see Evidence and Source Register'}."
                ),
                styles=styles,
                usable_width=usable_width,
                tone="red",
            )
        )
        elements.append(Spacer(1, 4 * mm))

    created_text = _format_timestamp(report.assessment_created_at, report.assessment_created_at_timezone)
    generated_text = _format_timestamp(report.report_generated_at, report.report_generated_at_timezone)
    meta_rows = [
        ["Report Metadata Field", "Recorded Value"],
        ["Report Schema Version", f"v{report.report_schema_version}"],
        ["Assessment ID", report.assessment_id],
        ["Assessment Created At", created_text],
        ["Report Generated At", generated_text],
        ["General Screening Label", report.executive_summary.general_screening_label or "Not recorded"],
        ["Executive Coverage Status", _readable_status(report.executive_summary.coverage_status)],
        ["Facility Snapshot Status", _readable_status(report.facility_profile.coverage_status)],
        [
            "OSM Saved Records (PDF Appendix)",
            f"{report.osm_evidence_summary.total_records} total saved; {pdf_osm_included} in PDF appendix; {pdf_osm_omitted} omitted",
        ],
        [
            "Report Quality Deduplication / Conflicts",
            f"{report.report_quality.exact_duplicates_deduplicated} exact duplicate(s) deduplicated; "
            f"{report.report_quality.conflicting_evidence_id_count} conflict group(s)",
        ],
    ]
    elements.append(Paragraph("Cover Page and Report Metadata", styles["SubHeading"]))
    elements.append(_styled_table(meta_rows, [usable_width * 0.36, usable_width * 0.64], styles, repeat_rows=1))
    elements.append(Spacer(1, 5 * mm))

    # Module coverage overview using canonical shared definitions
    elements.append(Paragraph("Report Section Coverage Overview", styles["SubHeading"]))
    overview_rows = [["#", "Report Section", "Coverage Status"]]
    for sec_def in PDF_SECTION_DEFINITIONS:
        sec_num = sec_def["number"]
        sec_id = sec_def["section_id"]
        sec_title = sec_def["title"]
        if sec_num == 1:
            status = report.executive_summary.coverage_status
        elif sec_num == 2:
            status = report.facility_profile.coverage_status
        else:
            sec = sections_by_id.get(sec_id)
            status = sec.coverage_status if sec else "unavailable"
        overview_rows.append([str(sec_num), sec_title, _readable_status(status)])
    elements.append(
        _styled_table(
            overview_rows,
            [usable_width * 0.08, usable_width * 0.64, usable_width * 0.28],
            styles,
            repeat_rows=1,
        )
    )
    return elements


def _build_executive_summary_section(
    *,
    report: FeasibilityReport,
    section: ReportSection | None,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    elements = _section_header(
        "1. Executive Summary",
        report.executive_summary.coverage_status,
        styles,
        usable_width,
    )
    if report.executive_summary.general_screening_label:
        elements.append(
            _p(f"General screening label: {report.executive_summary.general_screening_label}", styles["BodyMuted"])
        )
    elements.append(_p(report.executive_summary.summary, styles["Body"]))
    if section:
        elements.extend(_render_findings_list(section.findings, styles, usable_width))
        elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
        elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
        elements.extend(_render_bullet_group("Recommendations", section.recommendations, styles))
    return elements


def _build_phase8_section(
    *, title: str, section: ReportSection | None, details: dict[str, Any],
    kind: str, styles: StyleSheet1, usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "unavailable"
    elements = _section_header(title, status, styles, usable_width)
    if section:
        elements.append(_p(section.summary, styles["Body"]))
    if kind == "cost":
        elements.append(_p(
            "Rate provenance is submitted with the assessment and is not independently authenticated by this application.",
            styles["BodyMuted"],
        ))
        rows = [["Component", "Input and normalized quantity", "Rate and denominator", "Amount (INR)", "Provenance and scope"]]
        for item in details.get("component_costs", []) if isinstance(details.get("component_costs"), list) else []:
            if isinstance(item, dict):
                unit = item.get("unit")
                rate_unit = item.get("rate_unit")
                quantity = item.get("quantity")
                normalized_quantity = item.get("quantity_in_rate_units")
                quantity_lines = [f"Input: {_display_value(quantity)} {_display_value(unit)}"]
                if normalized_quantity is not None and rate_unit is not None and (
                    str(unit).strip().lower() != str(rate_unit).strip().lower()
                ):
                    quantity_lines.append(f"Normalized: {_display_value(normalized_quantity)} {rate_unit}")
                if item.get("formula"):
                    quantity_lines.append(f"Calculation: {_display_value(item.get('formula'))}")
                rate_basis = item.get("rate_basis")
                basis_label = {
                    "official_rate": "Official rate (submitted classification)",
                    "sourced_benchmark": "Sourced benchmark (submitted classification)",
                    "user_assumption": "User assumption",
                }.get(rate_basis, _display_value(rate_basis))
                provenance_lines = [
                    basis_label,
                    f"Source: {_display_value(item.get('source_name'))}",
                    f"Document: {_display_value(item.get('source_document'))}",
                    f"URL: {_display_value(item.get('source_url'))}",
                    f"Date: {_display_value(item.get('publication_or_effective_date'))}",
                    f"Geography: {_display_value(item.get('geographic_applicability'))}",
                    f"Scope: {_display_value(item.get('scope_note'))}",
                ]
                rows.append([
                    _display_value(item.get("component")),
                    "\n".join(quantity_lines),
                    f"₹{_display_value(item.get('rate_inr'))} per {_display_value(rate_unit)}",
                    _display_value(item.get("amount_inr")),
                    "\n".join(provenance_lines),
                ])
        if len(rows) > 1:
            elements.append(_styled_table(rows, [usable_width*.12, usable_width*.22, usable_width*.17, usable_width*.14, usable_width*.37], styles, repeat_rows=1))
        elements.append(_p(f"Total estimated cost: {_display_value(details.get('total_estimated_cost_inr'))} INR", styles["SubHeading"]))
    else:
        solar = details.get("rooftop_solar") if isinstance(details.get("rooftop_solar"), dict) else {}
        rows = [["Solar metric", "Saved value"],
                ["Indicative capacity", _format_phase8_metric(solar.get("capacity_kwp"), "kWp")],
                ["Monthly generation", _format_phase8_metric(solar.get("generation_monthly_kwh"), "kWh/month")],
                ["Annual generation", _format_phase8_metric(solar.get("generation_annual_kwh"), "kWh/year")],
                ["Demand offset", _format_phase8_metric(solar.get("demand_offset_percent"), "%")],
                ["Demand basis", _display_value(solar.get("demand_basis"))]]
        elements.append(_styled_table(rows, [usable_width*.32, usable_width*.68], styles, repeat_rows=1))
        provenance = solar.get("resource_provenance") if isinstance(solar.get("resource_provenance"), dict) else {}
        if provenance:
            elements.append(_p(f"Solar resource provenance: {_display_value(provenance.get('source_name'))}; {_display_value(provenance.get('source_url'))}; {_display_value(provenance.get('publication_or_effective_date'))}; geographic applicability: {_display_value(provenance.get('geographic_applicability'))}.", styles["BodyMuted"]))
    if section:
        elements.extend(_render_bullet_group("Assumptions", section.findings[0].assumptions if section.findings else [], styles))
        elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
        elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
        elements.extend(_render_bullet_group("Recommendations", section.recommendations, styles))
    return elements


def _format_phase8_metric(value: Any, unit: str) -> str:
    if value is None:
        return "Not available"
    if isinstance(value, (int, float)) and not math.isfinite(float(value)):
        return "Not available"
    return f"{_display_value(value)} {unit}"


def _build_facility_profile_section(
    *,
    report: FeasibilityReport,
    section: ReportSection | None,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    fp = report.facility_profile
    elements = _section_header("2. Facility Profile", fp.coverage_status, styles, usable_width)
    if fp.captured_at:
        elements.append(_p(f"Snapshot captured at: {fp.captured_at}", styles["BodyMuted"]))
    if fp.message:
        elements.append(
            _callout_box(
                title="Facility Snapshot Status",
                body=fp.message,
                styles=styles,
                usable_width=usable_width,
                tone="amber",
            )
        )
        elements.append(Spacer(1, 3 * mm))

    if fp.profile is not None:
        raw_fields = fp.profile.model_dump(mode="json")
        rows = [["Profile Field", "Saved Value", "Profile Field", "Saved Value"]]
        items = list(raw_fields.items())
        for idx in range(0, len(items), 2):
            k1, v1 = items[idx]
            val1 = _format_coord(v1, precision=5) if k1 in ("latitude", "longitude") else _display_value(v1)
            if idx + 1 < len(items):
                k2, v2 = items[idx + 1]
                val2 = _format_coord(v2, precision=5) if k2 in ("latitude", "longitude") else _display_value(v2)
                rows.append([_field_label(k1), val1 or "Not recorded", _field_label(k2), val2 or "Not recorded"])
            else:
                rows.append([_field_label(k1), val1 or "Not recorded", "", ""])
        col_w = [usable_width * 0.22, usable_width * 0.28, usable_width * 0.22, usable_width * 0.28]
        elements.append(_styled_table(rows, col_w, styles, repeat_rows=1))
    elif not fp.message:
        elements.append(_p("No facility profile fields were saved in this assessment snapshot.", styles["BodyMuted"]))

    if section:
        elements.extend(_render_findings_list(section.findings, styles, usable_width))
        elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
        elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
    return elements


def _build_energy_section(
    *,
    section: ReportSection | None,
    evidence_by_id: dict[str, ReportEvidence],
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "unavailable"
    elements = _section_header("3. Energy Assessment", status, styles, usable_width)
    if not section:
        elements.append(_p("Energy demand section was not present in the report.", styles["BodyMuted"]))
        return elements

    elements.append(_p(section.summary, styles["Body"]))

    # Render canonical saved calculation summary if present
    calc_evidence = next(
        (ev for eid, ev in evidence_by_id.items() if eid.startswith("saved-energy-assessment:")),
        None,
    )
    if calc_evidence and calc_evidence.details:
        d = calc_evidence.details
        kpi_rows = [
            ["Monthly Energy", "Average Operating Power", "Peak Demand", "Saved Method"],
            [
                _format_energy_mwh(d.get("monthly_energy_mwh")),
                _format_power_mw(d.get("average_operating_power_mw")),
                _format_power_mw(d.get("peak_demand_mw")),
                _display_value(d.get("method")),
            ],
        ]
        elements.append(
            _styled_table(kpi_rows, [usable_width * 0.22, usable_width * 0.24, usable_width * 0.20, usable_width * 0.34], styles, repeat_rows=1)
        )
        if d.get("formula"):
            elements.append(Spacer(1, 2 * mm))
            elements.append(_p(f"Formula: {d['formula']}", styles["Mono"]))
        intermediate = d.get("intermediate_values")
        if isinstance(intermediate, dict) and intermediate:
            int_text = "; ".join(f"{_field_label(k)}: {_display_value(v)}" for k, v in intermediate.items())
            elements.append(_p(f"Intermediate values: {int_text}", styles["BodyMuted"]))

        forecast = d.get("ml_forecast")
        if isinstance(forecast, dict):
            elements.append(Paragraph("ML Energy Forecast · Academic Prototype", styles["SubHeading"]))
            forecast_rows = [["Forecast field", "Saved value"]]
            forecast_rows.extend([
                ["Facility category", _display_value(forecast.get("facility_type"))],
                ["Building floor area", (
                    f"{_display_value(forecast.get('floor_area_value'))} {_display_value(forecast.get('floor_area_unit'))}"
                    + (f" (model input: {_display_value(forecast.get('floor_area_sqm'))} m²)" if forecast.get("floor_area_sqm") is not None else "")
                )],
            ])
            if forecast.get("available") is True:
                forecast_rows.extend([
                    ["Average monthly prediction", f"{_display_value(forecast.get('prediction_kwh_per_month'))} {forecast.get('unit') or 'kWh/month'}"],
                    ["Target definition", _display_value(forecast.get("target_definition"))],
                ])
            else:
                forecast_rows.append(["Status", "Unavailable"])
                if forecast.get("reason"):
                    forecast_rows.append(["Reason", _display_value(forecast.get("reason"))])
            model = forecast.get("model") if isinstance(forecast.get("model"), dict) else {}
            dataset = model.get("training_dataset") if isinstance(model.get("training_dataset"), dict) else {}
            for label, value in (
                ("Model", model.get("model_name")),
                ("Model version", model.get("model_version")),
                ("Trained at", model.get("trained_at")),
                ("Dataset", dataset.get("dataset_name")),
                ("Dataset version", dataset.get("dataset_version")),
                ("Dataset license", dataset.get("dataset_license")),
                ("Dataset source SHA-256", dataset.get("source_sha256")),
                ("Training building count", model.get("training_building_count")),
                ("Held-out building count", model.get("heldout_building_count")),
                ("Training month records", model.get("training_month_record_count")),
                ("Held-out month records", model.get("heldout_month_record_count")),
            ):
                if value is not None and value != "":
                    forecast_rows.append([label, _display_value(value)])

            def append_metric_row(label: str, values: Any, count_label: str | None = None) -> None:
                if not isinstance(values, dict):
                    return
                metric_values = []
                for key, metric_label in (("mae_kwh_per_month", "MAE"), ("rmse_kwh_per_month", "RMSE"), ("r2", "R²")):
                    value = values.get(key)
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                        metric_values.append(f"{metric_label} {_display_value(value)}" + (" kWh/month" if key != "r2" else ""))
                if metric_values:
                    suffix = f"; {count_label}" if count_label else ""
                    forecast_rows.append([label, ", ".join(metric_values) + suffix])

            append_metric_row("Held-out building-month row metrics (clustered within buildings)", model.get("heldout_metrics"))
            api_metrics = model.get("heldout_api_average_metrics")
            api_count = api_metrics.get("independent_building_count") if isinstance(api_metrics, dict) else None
            api_total = api_metrics.get("heldout_building_count") if isinstance(api_metrics, dict) else None
            count_label = None
            if isinstance(api_count, int) and isinstance(api_total, int):
                outside = api_metrics.get("unavailable_outside_training_support_count")
                incomplete = api_metrics.get("unavailable_actual_incomplete_count")
                count_label = f"{api_count} of {api_total} buildings with complete actuals and in-range inputs"
                if isinstance(outside, int) or isinstance(incomplete, int):
                    count_label += (
                        f"; {outside if isinstance(outside, int) else 0} outside area support"
                        f"; {incomplete if isinstance(incomplete, int) else 0} without complete 12-month actuals"
                    )
            append_metric_row("API-aligned average monthly metrics", api_metrics, count_label)
            api_baselines = model.get("heldout_api_average_baselines") if isinstance(model.get("heldout_api_average_baselines"), dict) else {}
            append_metric_row("Training-only global-mean baseline (same API subset)", api_baselines.get("training_global_mean"))
            append_metric_row("Training-only category-mean baseline (same API subset)", api_baselines.get("training_category_mean"))
            all_complete = model.get("heldout_all_complete_average_diagnostic") if isinstance(model.get("heldout_all_complete_average_diagnostic"), dict) else {}
            complete_count = all_complete.get("complete_actual_building_count")
            complete_scope = f"{complete_count} complete held-out targets; includes raw comparisons outside API support" if isinstance(complete_count, int) else "raw diagnostic; includes comparisons outside API support"
            append_metric_row(f"All complete-target held-out average diagnostic ({complete_scope})", all_complete.get("model"))
            diagnostic_baselines = all_complete.get("baselines") if isinstance(all_complete.get("baselines"), dict) else {}
            append_metric_row("All complete-target training global-mean baseline", diagnostic_baselines.get("training_global_mean"))
            append_metric_row("All complete-target training category-mean baseline", diagnostic_baselines.get("training_category_mean"))
            elements.append(_styled_table(forecast_rows, [usable_width * 0.34, usable_width * 0.66], styles, repeat_rows=1))
            forecast_limitations = forecast.get("limitations")
            if isinstance(forecast_limitations, list):
                elements.extend(_render_bullet_group("ML Forecast Limitations", [item for item in forecast_limitations if isinstance(item, str)], styles))

    inputs_evidence = evidence_by_id.get("facility-energy-inputs")
    if inputs_evidence and inputs_evidence.details:
        elements.append(Paragraph("Recorded Source Inputs", styles["SubHeading"]))
        input_rows = [["Input Field", "Recorded Value"]]
        for key, value in inputs_evidence.details.items():
            input_rows.append([_field_label(key), _display_value(value)])
        elements.append(_styled_table(input_rows, [usable_width * 0.42, usable_width * 0.58], styles, repeat_rows=1))

    elements.extend(_render_findings_list(section.findings, styles, usable_width))
    elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
    elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
    return elements


def _build_grid_infrastructure_section(
    *,
    section: ReportSection | None,
    evidence_by_id: dict[str, ReportEvidence],
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "not_evaluated"
    elements = _section_header("4. Registered Grid Infrastructure", status, styles, usable_width)
    asset_findings = [f for f in section.findings if f.finding_id.startswith("registered-asset-")] if section else []

    if asset_findings:
        elements.append(Paragraph("Registered Grid Assets & Conflicting Observations", styles["SubHeading"]))
        for finding in asset_findings:
            elements.extend(_render_findings_list([finding], styles, usable_width))
            obs_records = [
                evidence_by_id[eid]
                for eid in finding.evidence_ids
                if eid.startswith("grid-observation:") and eid in evidence_by_id
            ]
            if obs_records:
                is_conflict = (
                    finding.verification_status == "conflicting_records"
                    or finding.details.get("observation_conflict_detected") is True
                )
                if is_conflict:
                    elements.append(
                        _callout_box(
                            title=f"Conflicting Source Observations ({len(obs_records)} retained)",
                            body="All conflicting observations are displayed below; no source is selected as authoritative.",
                            styles=styles,
                            usable_width=usable_width,
                            tone="red",
                        )
                    )
                    elements.append(Spacer(1, 2 * mm))
                obs_rows = [
                    [
                        "Observation ID",
                        "Source Provider & Reference",
                        "Verification Status",
                        "Observed Name / Voltage / Rating",
                        "Retrieved & Quality Notes",
                    ]
                ]
                for obs in obs_records:
                    d = obs.details
                    attr_parts = []
                    if d.get("observed_name") is not None:
                        attr_parts.append(f"Name: {d['observed_name']}")
                    if d.get("observed_voltage_level") is not None:
                        attr_parts.append(f"Voltage: {d['observed_voltage_level']}")
                    if d.get("observed_transformer_rating_mva") is not None:
                        attr_parts.append(f"Nameplate: {d['observed_transformer_rating_mva']} MVA")
                    if d.get("observed_latitude") is not None and d.get("observed_longitude") is not None:
                        attr_parts.append(f"Coords: {d['observed_latitude']}, {d['observed_longitude']}")
                    src_text = obs.source_name + (f"\nRef: {obs.source_reference}" if obs.source_reference else "")
                    notes_parts = []
                    if obs.retrieved_at:
                        notes_parts.append(f"Retrieved: {obs.retrieved_at}")
                    if obs.quality_notes:
                        notes_parts.append("; ".join(obs.quality_notes))
                    obs_rows.append([
                        obs.evidence_id,
                        src_text,
                        _readable_status(obs.verification_status or "unspecified"),
                        "; ".join(attr_parts) or "Not recorded",
                        "\n".join(notes_parts) or "—",
                    ])
                col_w = [
                    usable_width * 0.17,
                    usable_width * 0.23,
                    usable_width * 0.16,
                    usable_width * 0.24,
                    usable_width * 0.20,
                ]
                elements.append(_styled_table(obs_rows, col_w, styles, repeat_rows=1))
                elements.append(Spacer(1, 3 * mm))
    else:
        status_finding = next(
            (finding for finding in section.findings if finding.finding_id == "registered-assets-unavailable"),
            None,
        ) if section else None
        message = (
            status_finding.statement
            if status_finding
            else "No registered grid asset records are included in this assessment snapshot."
        )
        elements.append(_p(message, styles["BodyMuted"]))

    return elements


def _build_grid_screening_section(
    *,
    section: ReportSection | None,
    evidence_by_id: dict[str, ReportEvidence],
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "not_evaluated"
    elements = _section_header("5. Grid Evidence Screening", status, styles, usable_width)
    if not section:
        elements.append(_p("Grid Evidence Screening section was not present.", styles["BodyMuted"]))
        return elements

    elements.append(_p(section.summary, styles["Body"]))

    other_findings = [f for f in section.findings if not f.finding_id.startswith("registered-asset-")]
    if other_findings:
        elements.append(Paragraph("Screening Findings", styles["SubHeading"]))
        elements.extend(_render_findings_list(other_findings, styles, usable_width, max_inline_osm_refs=5))

    elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
    elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
    elements.extend(_render_bullet_group("Module Recommendations", section.recommendations, styles))
    return elements


def _build_land_context_section(
    *,
    section: ReportSection | None,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "not_recorded"
    elements = _section_header("6. Land Context", status, styles, usable_width)
    if not section:
        elements.append(_p("Land-context assessment section was not present.", styles["BodyMuted"]))
        return elements

    elements.append(_p(section.summary, styles["Body"]))
    elements.append(
        _callout_box(
            title="Land Coverage Interpretation",
            body=(
                "Unavailable, failed, inconclusive, or no-mapped-feature indicator states describe data coverage only "
                "and are not evidence of unsuitable land. No combined suitability score is produced."
            ),
            styles=styles,
            usable_width=usable_width,
            tone="neutral",
        )
    )
    elements.append(Spacer(1, 2.5 * mm))

    if section.findings:
        rows = [["Indicator", "Status", "Source", "Summary / Observation", "Evidence ID"]]
        for finding in section.findings:
            raw_status = str(finding.details.get("status") or finding.evidence_type)
            label = finding.title.replace("Land-context indicator:", "").strip() or finding.title
            rows.append([
                label,
                _LAND_STATUS_LABELS.get(raw_status, _readable_status(raw_status)),
                finding.source_name or "Not recorded",
                finding.statement,
                ", ".join(finding.evidence_ids) or "—",
            ])
        col_w = [
            usable_width * 0.16,
            usable_width * 0.16,
            usable_width * 0.18,
            usable_width * 0.34,
            usable_width * 0.16,
        ]
        elements.append(_styled_table(rows, col_w, styles, repeat_rows=1))
    else:
        elements.append(_p("No land-context indicators were recorded for this assessment.", styles["BodyMuted"]))

    elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
    elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
    return elements


def _build_cea_section(
    *,
    section: ReportSection | None,
    evidence_by_id: dict[str, ReportEvidence],
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "unavailable"
    elements = _section_header("7. Regional Electricity Context", status, styles, usable_width)
    if not section:
        elements.append(_p("Regional electricity context section was not present.", styles["BodyMuted"]))
        return elements

    elements.append(_p(section.summary, styles["Body"]))
    elements.append(
        _callout_box(
            title="Regional Context Caveat",
            body="CEA Energy and Peak observations are state, region, or system-level context only; they do not establish local substation or transformer capacity.",
            styles=styles,
            usable_width=usable_width,
            tone="neutral",
        )
    )
    elements.append(Spacer(1, 2.5 * mm))

    energy_findings = [f for f in section.findings if f.finding_id.startswith("cea-energy-")]
    peak_findings = [f for f in section.findings if f.finding_id.startswith("cea-peak-")]

    if energy_findings:
        elements.append(Paragraph("CEA Regional Energy Observations", styles["SubHeading"]))
        elements.extend(_render_cea_metric_table("energy", energy_findings, evidence_by_id, styles, usable_width))
    if peak_findings:
        elements.append(Paragraph("CEA Regional Peak Observations", styles["SubHeading"]))
        elements.extend(_render_cea_metric_table("peak", peak_findings, evidence_by_id, styles, usable_width))

    other_cea = [
        f for f in section.findings
        if not f.finding_id.startswith("cea-energy-") and not f.finding_id.startswith("cea-peak-")
    ]
    if other_cea:
        elements.extend(_render_findings_list(other_cea, styles, usable_width))

    if not section.findings:
        elements.append(_p("No CEA regional observations were stored in this assessment snapshot.", styles["BodyMuted"]))

    elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
    elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
    return elements


def _render_cea_metric_table(
    metric: str,
    findings: list[ReportFinding],
    evidence_by_id: dict[str, ReportEvidence],
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    rows = [
        [
            "Geography & Evidence ID",
            "Reporting Periods & Actual Vintage",
            "Monthly Values",
            "Cumulative Values",
            "Unit, Revision & Provenance",
        ]
    ]
    for finding in findings:
        ev = next((evidence_by_id[eid] for eid in finding.evidence_ids if eid in evidence_by_id), None)
        obs = ev.details if ev else {}
        unit = str(obs.get("unit") or finding.unit or "unit not recorded")
        if metric == "energy":
            monthly_fields = (
                ("Req", obs.get("monthly_energy_requirement_mu"), unit),
                ("Supplied", obs.get("monthly_energy_supplied_mu"), unit),
                ("Not Supplied", obs.get("monthly_energy_not_supplied_mu"), unit),
                ("Not Supplied %", obs.get("monthly_energy_not_supplied_percent"), "%"),
            )
            cum_fields = (
                ("Req", obs.get("cumulative_energy_requirement_mu"), unit),
                ("Supplied", obs.get("cumulative_energy_supplied_mu"), unit),
                ("Not Supplied", obs.get("cumulative_energy_not_supplied_mu"), unit),
                ("Not Supplied %", obs.get("cumulative_energy_not_supplied_percent"), "%"),
            )
        else:
            monthly_fields = (
                ("Peak Demand", obs.get("monthly_peak_demand_mw"), unit),
                ("Peak Met", obs.get("monthly_peak_met_mw"), unit),
                ("Not Met", obs.get("monthly_demand_not_met_mw"), unit),
                ("Not Met %", obs.get("monthly_demand_not_met_percent"), "%"),
            )
            cum_fields = (
                ("Peak Demand", obs.get("cumulative_peak_demand_mw"), unit),
                ("Peak Met", obs.get("cumulative_peak_met_mw"), unit),
                ("Not Met", obs.get("cumulative_demand_not_met_mw"), unit),
                ("Not Met %", obs.get("cumulative_demand_not_met_percent"), "%"),
            )

        monthly_text = "\n".join(f"{lbl}: {val} {u}" for lbl, val, u in monthly_fields if val is not None) or "Not recorded"
        cum_text = "\n".join(f"{lbl}: {val} {u}" for lbl, val, u in cum_fields if val is not None) or "Not recorded"
        geo = f"{obs.get('geography_name') or finding.title}\n({obs.get('geography_type') or 'state'})\nID: {', '.join(finding.evidence_ids)}"
        prov_parts = [f"Unit: {unit}"]
        if finding.revision_status:
            prov_parts.append(f"Revision: {finding.revision_status}")
        if finding.source_document_name:
            prov_parts.append(f"Doc: {finding.source_document_name}")
        if finding.source_publication_date:
            prov_parts.append(f"Pub: {finding.source_publication_date}")
        if finding.retrieved_at:
            prov_parts.append(f"Retrieved: {finding.retrieved_at}")
        if finding.source_reference:
            prov_parts.append(f"Ref: {finding.source_reference}")

        rows.append([
            geo,
            finding.reporting_period_or_vintage or "Not recorded",
            monthly_text,
            cum_text,
            "\n".join(prov_parts),
        ])

    col_w = [
        usable_width * 0.18,
        usable_width * 0.22,
        usable_width * 0.18,
        usable_width * 0.18,
        usable_width * 0.24,
    ]
    return [_styled_table(rows, col_w, styles, repeat_rows=1), Spacer(1, 3 * mm)]


def _build_infrastructure_evidence_section(
    *,
    report: FeasibilityReport,
    section: ReportSection | None,
    gaps_section: ReportSection | None,
    styles: StyleSheet1,
    usable_width: float,
    pdf_osm_included: int,
    pdf_osm_omitted: int,
) -> list[Any]:
    status = section.coverage_status if section else "unavailable"
    elements = _section_header("8. Geographic Infrastructure and Technical Gaps", status, styles, usable_width)
    if section:
        elements.append(_p(section.summary, styles["Body"]))

    osm = report.osm_evidence_summary
    summary_rows = [
        ["OSM Snapshot Metric", "Value"],
        ["Total Saved OSM Records", str(osm.total_records)],
        ["Included in PDF Representative Appendix", str(pdf_osm_included)],
        ["Omitted from PDF", str(pdf_osm_omitted)],
        ["Exact Duplicates Deduplicated", str(osm.exact_duplicates_deduplicated)],
        ["Conflicting OSM Identity Groups", str(osm.conflicting_identity_count)],
        ["Paginated Full-Evidence Endpoint", osm.detail_endpoint],
    ]
    elements.append(_styled_table(summary_rows, [usable_width * 0.40, usable_width * 0.60], styles, repeat_rows=1))
    elements.append(Spacer(1, 2.5 * mm))
    elements.append(
        _callout_box(
            title="OSM Verification & Distance Caveat",
            body=(
                "OpenStreetMap observations are community-mapped and unverified. Straight-line geodesic distances "
                "to an OSM node coordinate or Overpass bounding-box center do not establish nearest-boundary distance, "
                "road distance, electrical path, or electrical connectivity."
            ),
            styles=styles,
            usable_width=usable_width,
            tone="amber",
        )
    )

    if section:
        osm_summary_finding = next((f for f in section.findings if f.finding_id == "osm-feature-summary"), None)
        if osm_summary_finding and isinstance(osm_summary_finding.details.get("category_counts"), dict):
            cat_counts = osm_summary_finding.details["category_counts"]
            if cat_counts:
                elements.append(Paragraph("Saved OSM Feature Category Breakdown", styles["SubHeading"]))
                cat_rows = [["Category", "Distinct Saved Records"]]
                for cat, count in cat_counts.items():
                    cat_rows.append([_readable_status(str(cat)), str(count)])
                elements.append(_styled_table(cat_rows, [usable_width * 0.65, usable_width * 0.35], styles, repeat_rows=1))

        # Render all findings (including osm-query-status and osm-conflicting-identities!)
        elements.extend(
            _render_findings_list(
                section.findings,
                styles,
                usable_width,
                max_inline_osm_refs=5,
                total_saved_osm=report.osm_evidence_summary.total_records,
                pdf_osm_included=pdf_osm_included,
                pdf_osm_omitted=pdf_osm_omitted,
            )
        )
        elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
        elements.extend(_render_bullet_group("Limitations", section.limitations, styles))

    # Technical gaps and risks
    if report.technical_gaps_and_risks or gaps_section:
        elements.append(Paragraph("Technical Gaps and Feasibility Risks", styles["SubHeading"]))
        if gaps_section:
            elements.append(_p(gaps_section.summary, styles["Body"]))
        if report.technical_gaps_and_risks:
            rows = [["Type", "Description", "Supporting Evidence IDs"]]
            for issue in report.technical_gaps_and_risks:
                rows.append([
                    _readable_status(issue.issue_type),
                    issue.description,
                    _format_evidence_refs(issue.evidence_ids, max_inline_osm=5),
                ])
            elements.append(
                _styled_table(
                    rows,
                    [usable_width * 0.17, usable_width * 0.56, usable_width * 0.27],
                    styles,
                    repeat_rows=1,
                )
            )

    return elements


def _build_regulatory_section(
    *,
    section: ReportSection | None,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "not_implemented"
    elements = _section_header("9. Regulatory Assessment", status, styles, usable_width)
    summary = (
        section.summary
        if section
        else "Regulatory document ingestion, retrieval, and citation are not implemented; no regulatory conclusion is available."
    )
    elements.append(
        _callout_box(
            title="Capability Not Implemented",
            body=summary,
            styles=styles,
            usable_width=usable_width,
            tone="neutral",
        )
    )
    if section:
        elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
        elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
        elements.extend(_render_bullet_group("Recommendations", section.recommendations, styles))
    return elements


def _build_actions_section(
    *,
    report: FeasibilityReport,
    section: ReportSection | None,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else ("available" if report.recommended_next_actions else "evaluated")
    elements = _section_header("12. Recommended Next Actions", status, styles, usable_width)
    if section:
        elements.append(_p(section.summary, styles["Body"]))
    if report.recommended_next_actions:
        rows = [["#", "Recommended Action", "Rationale", "Supporting Evidence IDs"]]
        for idx, action in enumerate(report.recommended_next_actions, start=1):
            rationale_parts = []
            if action.origin:
                rationale_parts.append(f"Origin: {action.origin}")
            if action.rationale:
                rationale_parts.append(action.rationale)
            if action.provenance:
                rationale_parts.append("Provenance: " + json.dumps(action.provenance, ensure_ascii=False, sort_keys=True, default=str))
            rows.append([
                str(idx),
                action.action,
                "\n".join(rationale_parts) or "—",
                _format_evidence_refs(action.evidence_ids, max_inline_osm=5),
            ])
        elements.append(
            _styled_table(
                rows,
                [usable_width * 0.06, usable_width * 0.44, usable_width * 0.25, usable_width * 0.25],
                styles,
                repeat_rows=1,
            )
        )
    else:
        elements.append(_p("No next actions were recorded for this assessment.", styles["BodyMuted"]))
    return elements


def _build_evidence_register_section(
    *,
    report: FeasibilityReport,
    section: ReportSection | None,
    non_osm_evidence: list[ReportEvidence],
    osm_appendix_records: list[ReportEvidence],
    osm_appendix_limit: int,
    pdf_osm_omitted: int,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else ("available" if report.evidence_register else "unavailable")
    elements = _section_header("13. Evidence and Data Sources", status, styles, usable_width)
    if section:
        elements.append(_p(section.summary, styles["Body"]))
        if section.findings:
            elements.append(Paragraph("Evidence Validation & Conflict Findings", styles["SubHeading"]))
            elements.extend(_render_findings_list(section.findings, styles, usable_width))

    elements.append(CondPageBreak(30 * mm))
    elements.append(Paragraph("Canonical Source Evidence Register (Non-OSM)", styles["TableSubHeading"]))
    if non_osm_evidence:
        rows = [
            [
                "Evidence ID & Type",
                "Source & Document / Record",
                "Period / Vintage & Unit",
                "Revision & Verification",
                "Quality Notes & Reference",
            ]
        ]
        for ev in non_osm_evidence:
            src_parts = [ev.source_name]
            if ev.source_document_name:
                src_parts.append(f"Doc: {ev.source_document_name}")
            if ev.source_record_id:
                src_parts.append(f"Record: {ev.source_record_id}")
            if ev.source_publication_date:
                src_parts.append(f"Pub: {ev.source_publication_date}")
            if ev.retrieved_at:
                src_parts.append(f"Retrieved: {ev.retrieved_at}")

            period_parts = []
            if ev.reporting_period_or_vintage:
                period_parts.append(ev.reporting_period_or_vintage)
            if ev.unit:
                period_parts.append(f"Unit: {ev.unit}")

            rev_parts = []
            if ev.revision_status:
                rev_parts.append(f"Revision: {ev.revision_status}")
            if ev.verification_status:
                rev_parts.append(f"Verification: {_readable_status(ev.verification_status)}")

            notes_parts = list(ev.quality_notes)
            if ev.source_reference:
                notes_parts.append(f"Ref: {_format_reference(ev.source_reference)}")

            formatted_eid = _format_evidence_id(ev.evidence_id)
            rows.append([
                f"{formatted_eid}\n[{_readable_status(ev.evidence_type)}]",
                "\n".join(src_parts),
                "\n".join(period_parts) or "—",
                "\n".join(rev_parts) or "—",
                "\n".join(notes_parts) or "—",
            ])
        col_w = [
            usable_width * 0.25,
            usable_width * 0.22,
            usable_width * 0.18,
            usable_width * 0.13,
            usable_width * 0.22,
        ]
        elements.append(_styled_table(rows, col_w, styles, repeat_rows=1))
    else:
        elements.append(_p("No non-OSM evidence records were saved with this assessment.", styles["BodyMuted"]))

    # Representative OSM Appendix (bounded by report_pdf_osm_appendix_limit)
    osm = report.osm_evidence_summary
    elements.append(Spacer(1, 4 * mm))
    elements.append(CondPageBreak(30 * mm))
    elements.append(Paragraph("Representative OSM Evidence Appendix (Community-Mapped / Unverified)", styles["TableSubHeading"]))
    elements.append(
        _p(
            f"Total saved OSM records: {osm.total_records} | "
            f"Included in this PDF appendix: {len(osm_appendix_records)} (configured limit: {osm_appendix_limit}) | "
            f"Omitted from PDF: {pdf_osm_omitted}. "
            f"Full saved OSM records remain inspectable via the paginated API endpoint: {osm.detail_endpoint}",
            styles["Body"],
        )
    )
    elements.append(
        _p(
            "Warning: All OSM entries are community-mapped and unverified. Distance values are straight-line geodesic "
            "measurements and do not establish electrical connectivity or utility asset verification.",
            styles["BodyMuted"],
        )
    )

    # Surface OSM identity conflicts even if they fall beyond the appendix cutoff!
    osm_conflict_ids = [
        eid for eid in report.report_quality.conflicting_evidence_ids if eid.startswith("osm:")
    ]
    if osm.conflicting_identity_count > 0 or osm_conflict_ids:
        elements.append(
            _callout_box(
                title=f"OSM Identity Conflicts Detected ({osm.conflicting_identity_count} group(s))",
                body=(
                    "Conflicting saved OSM records share an element identity and remain preserved separately "
                    "regardless of the PDF appendix cutoff. Conflicting IDs: "
                    f"{', '.join(osm_conflict_ids) or 'see paginated OSM evidence endpoint'}."
                ),
                styles=styles,
                usable_width=usable_width,
                tone="red",
            )
        )
        elements.append(Spacer(1, 2.5 * mm))

    if osm_appendix_records:
        osm_rows = [
            ["OSM ID", "Name & Category", "Coordinates", "Distance & Basis", "Relevant Tags", "Verification / Flags"]
        ]
        for ev in osm_appendix_records:
            d = ev.details
            name = str(d.get("name") or "Unnamed feature")
            category = _readable_status(str(d.get("category") or d.get("power_tag") or "unspecified"))
            lat = _format_coord(d.get("latitude"))
            lon = _format_coord(d.get("longitude"))
            coords = f"{lat}, {lon}" if lat and lon else "Not recorded"
            dist_val = d.get("distance_m")
            dist_str = _format_distance_m(dist_val)
            basis = _readable_status(str(d.get("distance_basis") or "unspecified"))
            tags = d.get("tags")
            if isinstance(tags, dict) and tags:
                tag_str = ", ".join(f"{k}={v}" for k, v in list(tags.items())[:6])
            else:
                tag_str = "None recorded"
            status_str = _readable_status(ev.verification_status or "community_mapped_unverified")
            clean_notes = [n for n in ev.quality_notes if "not independently verified" not in n.lower()][:2]
            flags = f"{status_str}\n({'; '.join(clean_notes)})" if clean_notes else status_str

            rec_id = ev.source_record_id
            if rec_id and rec_id in ev.evidence_id:
                id_str = _format_evidence_id(ev.evidence_id)
            elif rec_id:
                id_str = f"{_format_evidence_id(ev.evidence_id)}\n({rec_id})"
            else:
                id_str = _format_evidence_id(ev.evidence_id)

            osm_rows.append([
                id_str,
                f"{name}\n[{category}]",
                coords,
                f"{dist_str}\n({basis})",
                tag_str,
                flags,
            ])
        col_w = [
            usable_width * 0.16,
            usable_width * 0.18,
            usable_width * 0.14,
            usable_width * 0.15,
            usable_width * 0.19,
            usable_width * 0.18,
        ]
        elements.append(_styled_table(osm_rows, col_w, styles, repeat_rows=1))
    elif osm.total_records > 0:
        elements.append(
            _p(
                "PDF OSM appendix detail limit is set to 0; all saved OSM records remain available via the paginated endpoint above.",
                styles["BodyMuted"],
            )
        )
    else:
        elements.append(_p("No OSM feature records were saved with this assessment.", styles["BodyMuted"]))

    if section:
        elements.extend(_render_bullet_group("Missing Information", section.missing_information, styles))
        elements.extend(_render_bullet_group("Limitations", section.limitations, styles))
    return elements


def _build_methodology_section(
    *,
    report: FeasibilityReport,
    section: ReportSection | None,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    status = section.coverage_status if section else "evaluated"
    elements = _section_header("14. Methodology and Limitations", status, styles, usable_width)
    if section:
        elements.append(_p(section.summary, styles["Body"]))
    elements.append(
        _callout_box(
            title="Binding Scope Statement",
            body=report.determination,
            styles=styles,
            usable_width=usable_width,
            tone="amber",
        )
    )
    elements.append(Spacer(1, 2.5 * mm))
    elements.extend(_render_bullet_group("Methodology Notes & Limitations", report.methodology_and_limitations, styles))
    return elements


def _section_header(
    title: str,
    coverage_status: str,
    styles: StyleSheet1,
    usable_width: float,
) -> list[Any]:
    table = Table(
        [[_p(title, styles["SectionHeading"]), _p(f"Status: {_readable_status(coverage_status)}", styles["StatusLabel"])]],
        colWidths=[usable_width * 0.72, usable_width * 0.28],
    )
    table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LINEBELOW", (0, 0), (-1, 0), 1.0, _COLOR_NAVY),
        ])
    )
    return [CondPageBreak(28 * mm), KeepTogether([table, Spacer(1, 2 * mm)])]


def _render_findings_list(
    findings: list[ReportFinding],
    styles: StyleSheet1,
    usable_width: float,
    *,
    max_inline_osm_refs: int = 8,
    total_saved_osm: int | None = None,
    pdf_osm_included: int | None = None,
    pdf_osm_omitted: int | None = None,
) -> list[Any]:
    if not findings:
        return []
    rows = [["Finding & Type", "Statement & Source Provenance", "Evidence IDs & Notes"]]
    for finding in findings:
        left = f"{finding.title}\n[{_readable_status(finding.evidence_type)}]"
        statement = finding.statement
        if finding.finding_id == "osm-feature-summary" and total_saved_osm is not None and pdf_osm_included is not None:
            omitted = pdf_osm_omitted if pdf_osm_omitted is not None else max(0, total_saved_osm - pdf_osm_included)
            statement = (
                f"Identified {total_saved_osm} total saved OpenStreetMap feature record(s) within the assessment "
                f"bounding box ({pdf_osm_included} included in PDF representative appendix; "
                f"{omitted} omitted from PDF appendix; all {total_saved_osm} inspectable via paginated endpoint)."
            )
        middle_parts = [_clean_narrative_floats(statement)]
        meta_bits = []
        if finding.source_name:
            meta_bits.append(f"Source: {finding.source_name}")
        if finding.source_document_name:
            meta_bits.append(f"Doc: {finding.source_document_name}")
        if finding.reporting_period_or_vintage:
            meta_bits.append(f"Period: {finding.reporting_period_or_vintage}")
        if finding.unit:
            meta_bits.append(f"Unit: {finding.unit}")
        if finding.revision_status:
            meta_bits.append(f"Revision: {finding.revision_status}")
        if finding.verification_status:
            meta_bits.append(f"Verification: {_readable_status(finding.verification_status)}")
        if meta_bits:
            middle_parts.append(" | ".join(meta_bits))
        if finding.recommended_next_action:
            middle_parts.append(f"Next action: {finding.recommended_next_action}")

        right_parts = []
        if finding.evidence_ids:
            right_parts.append("IDs: " + _format_evidence_refs(finding.evidence_ids, max_inline_osm=max_inline_osm_refs))
        if finding.quality_notes:
            right_parts.append("Notes: " + "; ".join(finding.quality_notes))
        if finding.limitations:
            right_parts.append("Limits: " + "; ".join(finding.limitations))

        rows.append([left, "\n".join(middle_parts), "\n".join(right_parts) or "—"])

    return [
        Spacer(1, 2 * mm),
        _styled_table(
            rows,
            [usable_width * 0.22, usable_width * 0.50, usable_width * 0.28],
            styles,
            repeat_rows=1,
        ),
        Spacer(1, 2 * mm),
    ]


def _render_bullet_group(title: str, items: list[str], styles: StyleSheet1) -> list[Any]:
    if not items:
        return []
    elements: list[Any] = [Paragraph(_safe_text(title), styles["SubHeading"])]
    for item in items:
        elements.append(_p(f"• {item}", styles["BulletItem"]))
    return elements


def _callout_box(
    *,
    title: str,
    body: str,
    styles: StyleSheet1,
    usable_width: float,
    tone: str = "amber",
) -> Table:
    if tone == "red":
        bg, border, title_style = _COLOR_RED_BG, _COLOR_RED_BORDER, styles["WarningTitle"]
    elif tone == "neutral":
        bg, border, title_style = _COLOR_SURFACE_ALT, _COLOR_SLATE, styles["SubHeading"]
    else:
        bg, border, title_style = _COLOR_AMBER_BG, _COLOR_AMBER_BORDER, styles["CalloutTitle"]

    content = [[[_p(title, title_style), _p(body, styles["CalloutBody"])]]]
    box = Table(content, colWidths=[usable_width])
    box.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), bg),
            ("LINEBEFORE", (0, 0), (0, -1), 3.0, border),
            ("BOX", (0, 0), (-1, -1), 0.5, _COLOR_BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    return box


def _styled_table(
    rows: list[list[str]],
    col_widths: list[float],
    styles: StyleSheet1,
    *,
    repeat_rows: int = 1,
) -> LongTable:
    formatted_rows: list[list[Paragraph]] = []
    for row_index, row in enumerate(rows):
        is_header = row_index < repeat_rows
        style = styles["TableHeader"] if is_header else styles["TableCell"]
        formatted_row = []
        for col_index, cell in enumerate(row):
            cell_style = (
                style
                if is_header
                else (styles["TableCellBold"] if col_index == 0 and len(row) == 2 else style)
            )
            formatted_row.append(_p(cell, cell_style, truncate_long=not is_header))
        formatted_rows.append(formatted_row)

    table = LongTable(formatted_rows, colWidths=col_widths, repeatRows=repeat_rows, splitByRow=1)
    style_cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, repeat_rows - 1), _COLOR_NAVY),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, _COLOR_BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for row_index in range(repeat_rows, len(formatted_rows)):
        if row_index % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, row_index), (-1, row_index), _COLOR_SURFACE))
    table.setStyle(TableStyle(style_cmds))
    return table


def _p(text: Any, style: ParagraphStyle, *, truncate_long: bool = False) -> Paragraph:
    raw = str(text) if text is not None else ""
    if truncate_long and len(raw) > _MAX_CELL_TEXT_CHARS:
        raw = raw[:_MAX_CELL_TEXT_CHARS] + " … [truncated for PDF layout; full value preserved in saved JSON snapshot]"
    escaped = _safe_text(raw).replace("\n", "<br/>")
    return Paragraph(escaped, style)


def sanitize_source_text(value: Any, fallback: str = "Not recorded") -> str:
    """Sanitize arbitrary external/source text for safe display in PDF reports.

    Strips null bytes and disallowed control characters, preserves valid Unicode,
    punctuation, numbers, units, and regional names, returning fallback if empty.
    """
    if value is None:
        return fallback
    raw = str(value)
    cleaned = _CONTROL_CHAR_RE.sub("", raw)
    if not cleaned.strip():
        return fallback
    return cleaned


def _safe_text(text: Any, fallback: str = "") -> str:
    """Sanitize and format text for ReportLab Paragraph markup.

    Strips control characters, escapes XML entities, wraps supported Indic script
    runs (Devanagari, Kannada, Tamil, Telugu) in dedicated font tags, and emits
    clear non-blocking warnings for unsupported complex scripts.
    """
    if text is None:
        return fallback
    raw = str(text)
    cleaned = _CONTROL_CHAR_RE.sub("", raw)
    if not cleaned.strip() and fallback:
        return fallback

    # Replace unsupported complex scripts with an explicit warning and Unicode codepoints
    # to prevent ReportLab from emitting missing-glyph null bytes (\x00).
    def _sanitize_unsupported(match: re.Match[str]) -> str:
        chars = match.group(0)
        codes = " ".join(f"U+{ord(c):04X}" for c in chars)
        return f" [Warning: Contains characters from unsupported script ({codes}) that cannot be rendered reliably in PDF] "

    cleaned = _UNSUPPORTED_SCRIPT_RE.sub(_sanitize_unsupported, cleaned)

    escaped = escape(cleaned)
    formatted = _DEVANAGARI_RE.sub(r'<font name="NotoSansDevanagari">\1</font>', escaped)
    formatted = _KANNADA_RE.sub(r'<font name="NotoSansKannada">\1</font>', formatted)
    formatted = _TAMIL_RE.sub(r'<font name="NotoSansTamil">\1</font>', formatted)
    formatted = _TELUGU_RE.sub(r'<font name="NotoSansTelugu">\1</font>', formatted)

    return formatted


def validate_indic_shaping(text: str, script: str) -> dict[str, Any]:
    """Validate complex-script shaping using HarfBuzz for a given text and script.

    Verifies that the text shapes through the font's OpenType GSUB/GPOS tables
    without missing glyphs (.notdef or gid 0).
    """
    _register_fonts()
    script_to_font = {
        "kannada": (_FONT_KANNADA, _FONTS_DIR / "NotoSansKannada-Regular.ttf"),
        "devanagari": (_FONT_DEVANAGARI, _FONTS_DIR / "NotoSansDevanagari-Regular.ttf"),
        "hindi": (_FONT_DEVANAGARI, _FONTS_DIR / "NotoSansDevanagari-Regular.ttf"),
        "tamil": (_FONT_TAMIL, _FONTS_DIR / "NotoSansTamil-Regular.ttf"),
        "telugu": (_FONT_TELUGU, _FONTS_DIR / "NotoSansTelugu-Regular.ttf"),
    }
    font_info = script_to_font.get(script.lower())
    if not font_info:
        raise ValueError(f"Unsupported script: {script}")

    font_name, font_path = font_info
    try:
        import uharfbuzz

        blob = uharfbuzz.Blob.from_file_path(str(font_path))
        face = uharfbuzz.Face(blob)
        font = uharfbuzz.Font(face)
        buf = uharfbuzz.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        uharfbuzz.shape(font, buf)

        infos = buf.glyph_infos
        names = [font.glyph_to_string(info.codepoint) for info in infos]
        has_notdef = any(info.codepoint == 0 or name == ".notdef" for info, name in zip(infos, names))

        return {
            "valid": not has_notdef,
            "script": script,
            "font": font_name,
            "glyph_count": len(infos),
            "glyph_names": names,
            "has_notdef": has_notdef,
            "shaped": True,
        }
    except ImportError:
        return {
            "valid": True,
            "script": script,
            "font": font_name,
            "shaped": False,
            "warning": "uharfbuzz not available for offline shaping validation",
        }


def _format_evidence_id(eid: str) -> str:
    """Format long evidence IDs for clean wrapping at semantic boundaries (: and -)."""
    if not eid:
        return ""
    if ":" in eid:
        prefix, rest = eid.split(":", 1)
        if len(rest) > 20 and "-" in rest:
            parts = rest.split("-")
            if len(parts) >= 5:
                # UUID: split after 2nd hyphen
                rest = f"{parts[0]}-{parts[1]}-\n{parts[2]}-{parts[3]}-{parts[4]}"
        return f"{prefix}:\n{rest}"
    return eid


def _format_reference(ref: str) -> str:
    """Break long URLs or references at slashes and domains for readable wrapping."""
    if not ref:
        return ""
    if ref.startswith("http://") or ref.startswith("https://"):
        return (
            ref.replace("://", "://\n")
            .replace(".fr/", ".fr/\n")
            .replace(".org/", ".org/\n")
            .replace(".com/", ".com/\n")
            .replace(".gov.in/", ".gov.in/\n")
        )
    return ref


def _format_number(val: Any, precision: int = 2, *, strip_trailing_zeros: bool = True) -> str:
    """Format numeric values cleanly for PDF display without mutating source data."""
    if val is None or val == "":
        return "Not recorded"
    if isinstance(val, int):
        return f"{val:,}"
    if isinstance(val, float):
        if val.is_integer():
            return f"{int(val):,}"
        formatted = f"{val:,.{precision}f}"
        if strip_trailing_zeros and "." in formatted:
            formatted = formatted.rstrip("0").rstrip(".")
        return formatted
    return str(val)


def _format_power_mw(val: Any) -> str:
    """Format power in MW (e.g. 0.288 MW, not 0.28846153846153844 MW)."""
    if val is None or val == "":
        return "Unavailable"
    if isinstance(val, (int, float)):
        fval = float(val)
        if fval.is_integer():
            return f"{fval:.1f} MW"
        raw_str = f"{fval:.10f}".rstrip("0")
        dec_part = raw_str.split(".")[1] if "." in raw_str else ""
        if len(dec_part) > 3:
            if len(dec_part) == 4 and raw_str.endswith("5"):
                return f"{raw_str} MW"
            return f"{fval:.3f}".rstrip("0").rstrip(".") + " MW"
        return f"{raw_str} MW"
    return f"{val} MW"


def _format_energy_mwh(val: Any) -> str:
    """Format energy in MWh cleanly (e.g. 120.0 MWh, 207.69 MWh)."""
    if val is None or val == "":
        return "Unavailable"
    if isinstance(val, (int, float)):
        fval = float(val)
        if fval.is_integer():
            return f"{fval:.1f} MWh"
        return f"{_format_number(fval, precision=2)} MWh"
    return f"{val} MWh"


def _format_distance_m(val: Any) -> str:
    """Format distance in metres with 1 decimal place (e.g. 1115.2 m, not 1115.1793979990641 m)."""
    if val is None or val == "":
        return "Not recorded"
    if isinstance(val, (int, float)):
        return f"{float(val):.1f} m"
    return f"{val} m"


def _format_coord(val: Any, precision: int = 5) -> str:
    """Format latitude/longitude to 5 decimal places (~1m geodesic precision)."""
    if val is None or val == "":
        return ""
    if isinstance(val, (int, float)):
        return f"{float(val):.{precision}f}"
    return str(val)


def _clean_narrative_floats(text: str) -> str:
    """Format long floats in narrative finding statements for clean PDF display."""
    if not text:
        return ""

    # Distances in metres: e.g. 1115.1793979990641 m -> 1115.2 m
    def repl_dist(m: re.Match[str]) -> str:
        return f"{float(m.group(1)):.1f} {m.group(2)}"

    text = re.sub(r"\b(\d+\.\d{2,})\s*(m)\b", repl_dist, text)

    # General floats with > 3 decimal places (e.g. 0.28846153846153844 MW -> 0.288 MW)
    def repl_float(m: re.Match[str]) -> str:
        fval = float(m.group(0))
        formatted = f"{fval:.3f}".rstrip("0").rstrip(".")
        return formatted or "0"

    return re.sub(r"\b\d+\.\d{4,}\b", repl_float, text)


def _format_evidence_refs(evidence_ids: list[str], *, max_inline_osm: int = 5) -> str:
    if not evidence_ids:
        return "—"
    non_osm = [eid for eid in evidence_ids if not eid.startswith("osm:")]
    osm = [eid for eid in evidence_ids if eid.startswith("osm:")]
    shown = non_osm + osm[:max_inline_osm]
    extra_osm = max(0, len(osm) - max_inline_osm)
    text = ", ".join(shown)
    if extra_osm > 0:
        suffix = f"+{extra_osm} more OSM record(s)"
        text = f"{text}, {suffix}" if text else suffix
    return text


def _format_timestamp(value: Any, tz_label: str) -> str:
    iso = value.isoformat().replace("+00:00", "Z") if hasattr(value, "isoformat") else str(value)
    if tz_label == "unknown":
        return f"{iso} (timezone unknown — stored without offset)"
    return f"{iso} ({tz_label})"


def _readable_status(value: str) -> str:
    return value.replace("_", " ").strip().capitalize()


def _field_label(key: str) -> str:
    return key.replace("_", " ").strip().title()


def _display_value(value: Any) -> str:
    if value is None or value == "":
        return "Not recorded"
    if isinstance(value, float):
        return _format_number(value, precision=3)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)
