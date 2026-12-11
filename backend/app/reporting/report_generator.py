from __future__ import annotations

from html import escape
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)


def _text(value: Any, limit: int = 1800) -> str:
    if value is None:
        return "Not available"
    if isinstance(value, (dict, list)):
        import json
        value = json.dumps(value, ensure_ascii=False, default=str)
    return escape(str(value)[:limit]).replace("\n", "<br/>")


def generate_pdf(report: dict[str, Any]) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=17 * mm,
        leftMargin=17 * mm,
        topMargin=17 * mm,
        bottomMargin=17 * mm,
        title=f"ATLAS Analysis Report {report.get('report_id', '')}",
        author="ATLAS Change Intelligence",
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="AtlasTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        fontSize=21,
        leading=26,
        textColor=colors.HexColor("#172554"),
        spaceAfter=5 * mm,
    ))
    styles.add(ParagraphStyle(
        name="AtlasSection",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=5 * mm,
        spaceAfter=2 * mm,
    ))
    styles.add(ParagraphStyle(
        name="AtlasBody",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=12,
        spaceAfter=2 * mm,
    ))
    styles.add(ParagraphStyle(
        name="AtlasSmall",
        parent=styles["BodyText"],
        fontSize=7.5,
        leading=10,
    ))

    story = [
        Paragraph("ATLAS", styles["AtlasTitle"]),
        Paragraph("AI-Assisted Software Change Intelligence", styles["Heading3"]),
        Spacer(1, 3 * mm),
        Paragraph("Analysis Report", styles["Heading1"]),
    ]

    metadata = [
        ["Report ID", _text(report.get("report_id"))],
        ["Generated (UTC)", _text(report.get("created_at"))],
        ["Repository", _text(report.get("repository"))],
        ["Base / Target", _text(report.get("commits"))],
    ]
    table = Table(metadata, colWidths=[37 * mm, 135 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8EEF9")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([table, Paragraph("Analysis Summary", styles["AtlasSection"])])

    summary = report.get("summary") or {}
    summary_rows = [["Metric", "Count"]]
    for key in ("entities", "relationships", "changed_entities", "findings"):
        summary_rows.append([key.replace("_", " ").title(), str(summary.get(key, 0))])

    summary_table = Table(summary_rows, colWidths=[85 * mm, 87 * mm])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DBEAFE")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(summary_table)

    story.append(Paragraph("Changed Entities", styles["AtlasSection"]))
    changed = report.get("changed_entities") or []
    if not changed:
        story.append(Paragraph("No changed entities were recorded.", styles["AtlasBody"]))
    for item in changed:
        impact = item.get("impact") or {}
        block = [
            Paragraph(
                f"<b>{_text(item.get('name'))}</b> "
                f"({_text(item.get('change_type'))})",
                styles["AtlasBody"],
            ),
            Paragraph(
                f"File: {_text(item.get('file'))} | Type: {_text(item.get('type'))}",
                styles["AtlasSmall"],
            ),
            Paragraph(f"Evidence: {_text(item.get('evidence'))}", styles["AtlasSmall"]),
            Paragraph(
                f"Direct impact: {_text(impact.get('direct', []))}<br/>"
                f"Indirect impact: {_text(impact.get('indirect', []))}",
                styles["AtlasSmall"],
            ),
            Spacer(1, 2 * mm),
        ]
        story.append(KeepTogether(block))

    story.append(Paragraph("Findings", styles["AtlasSection"]))
    findings = report.get("findings") or []
    if not findings:
        story.append(Paragraph("No findings were recorded.", styles["AtlasBody"]))

    for finding in findings:
        evidence_lines = []
        for evidence in finding.get("evidence") or []:
            if isinstance(evidence, dict):
                evidence_lines.append(
                    f"{evidence.get('type', 'evidence')}: "
                    f"{evidence.get('description', '')} "
                    f"({evidence.get('file_path') or 'no file'}"
                    f"{':' + str(evidence.get('line_start')) if evidence.get('line_start') else ''})"
                )
            else:
                evidence_lines.append(str(evidence))

        block = [
            Paragraph(
                f"<b>{_text(finding.get('title'))}</b> "
                f"[{_text(finding.get('severity'))} | {_text(finding.get('category'))}]",
                styles["AtlasBody"],
            ),
            Paragraph(_text(finding.get("description")), styles["AtlasBody"]),
            Paragraph(
                f"Confidence: {_text(finding.get('confidence'))} | "
                f"Source: {_text(finding.get('source'))}",
                styles["AtlasSmall"],
            ),
        ]
        if evidence_lines:
            block.append(Paragraph(
                "Evidence: " + _text(evidence_lines, 3000),
                styles["AtlasSmall"],
            ))
        block.append(Spacer(1, 2 * mm))
        story.append(KeepTogether(block))

    ai = report.get("ai_analysis") or {}
    if ai:
        story.append(Paragraph("AI Analysis", styles["AtlasSection"]))
        for key in ("status", "executive_summary", "overall_risk", "risk_reasons",
                    "intent_conflicts", "recommendations", "limitations"):
            if ai.get(key) not in (None, "", [], {}):
                story.append(Paragraph(
                    f"<b>{_text(key.replace('_', ' ').title())}:</b> "
                    f"{_text(ai.get(key), 3000)}",
                    styles["AtlasBody"],
                ))

    story.extend([
        Spacer(1, 5 * mm),
        Paragraph(
            "This report records the analysis result at generation time. "
            "Static impact and coverage findings are not proof of runtime test failures.",
            styles["AtlasSmall"],
        ),
    ])

    document.build(story)
    return buffer.getvalue()
