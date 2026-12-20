"""Investigation report generation blueprint (PDF & CSV exports)."""

from __future__ import annotations

import csv
import io

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select

from app.audit import record_access_log
from app.blueprints.evidence import _get_visible_evidence
from app.crypto.hashing import sha256_bytes
from app.errors import APIError
from app.extensions import get_db
from app.models import AccessLog, Evidence, Report, UserRole, VerificationLog
from app.security.rbac import get_current_user, roles_required

reports_bp = Blueprint("reports", __name__, url_prefix="/api/v1/reports")


def _build_pdf_bytes(
    title: str,
    metadata_rows: list[list[str]],
    sections: list[tuple[str, list[str], list[list[str]]]],
) -> bytes:
    """Render a clean, uncompressed (searchable) PDF report with ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36,
        pageCompression=0,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Blockchain-Based Crime Evidence Management System", styles["Heading3"]),
        Paragraph(title, styles["Title"]),
        Spacer(1, 10),
    ]

    if metadata_rows:
        meta_table = Table(metadata_rows, colWidths=[150, 360])
        meta_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (0, -1), colors.white),
                    ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#f8fafc")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(meta_table)
        story.append(Spacer(1, 14))

    for sec_title, headers, rows in sections:
        story.append(Paragraph(sec_title, styles["Heading2"]))
        story.append(Spacer(1, 6))
        if not rows:
            story.append(Paragraph("No records found.", styles["Normal"]))
            story.append(Spacer(1, 10))
            continue
        col_width = int(510 / max(1, len(headers)))
        data = [headers, *rows]
        tbl = Table(data, colWidths=[col_width] * len(headers), repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 12))

    doc.build(story)
    return buf.getvalue()


def _parse_format(default: str = "pdf") -> str:
    fmt = request.args.get("format", default).strip().lower()
    if fmt not in {"pdf", "csv"}:
        raise APIError(400, "INVALID_FORMAT", "Supported report formats are 'pdf' and 'csv'.")
    return fmt


@reports_bp.get("/evidence/<evidence_id>")
@jwt_required()
def export_evidence_report(evidence_id: str):
    """Export full evidence, hash, custody timeline, and verification report as PDF or CSV."""
    user = get_current_user()
    db = get_db()
    fmt = _parse_format("pdf")
    ev = _get_visible_evidence(db, user, evidence_id)
    verifications = db.scalars(
        select(VerificationLog)
        .where(VerificationLog.evidence_id == ev.evidence_id)
        .order_by(VerificationLog.created_at.asc())
    ).all()

    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            [
                "Section",
                "Evidence ID",
                "Field / Action",
                "Value / Actor",
                "Timestamp / Hash",
                "Tx Hash / Note",
            ]
        )
        writer.writerow(
            [
                "Metadata",
                ev.evidence_id,
                "Case Ref",
                ev.case_ref,
                ev.collected_at.isoformat(),
                ev.collection_location,
            ]
        )
        writer.writerow(
            ["Metadata", ev.evidence_id, "Title", ev.title, ev.status.value, ev.original_filename]
        )
        writer.writerow(
            [
                "Hashes",
                ev.evidence_id,
                "Plaintext SHA-256",
                ev.plaintext_sha256,
                ev.tx_hash,
                f"Block {ev.block_number}",
            ]
        )
        writer.writerow(
            [
                "Hashes",
                ev.evidence_id,
                "Ciphertext SHA-256",
                ev.ciphertext_sha256,
                ev.storage_provider,
                ev.storage_id,
            ]
        )
        for ce in ev.custody_events:
            from_name = ce.from_user.username if ce.from_user else "N/A"
            to_name = ce.to_user.username if ce.to_user else "N/A"
            writer.writerow(
                [
                    "Custody",
                    ev.evidence_id,
                    ce.action,
                    f"{from_name} -> {to_name}",
                    ce.event_timestamp.isoformat(),
                    f"{ce.tx_hash} | {ce.note}",
                ]
            )
        for vl in verifications:
            writer.writerow(
                [
                    "Verification",
                    ev.evidence_id,
                    vl.overall_result,
                    vl.verified_by.username,
                    vl.created_at.isoformat(),
                    f"{vl.tx_hash or ''} | {vl.failure_reason or 'Intact'}",
                ]
            )
        payload = out.getvalue().encode("utf-8")
        mime = "text/csv"
        filename = f"{ev.evidence_id}_report.csv"
    else:
        meta_rows = [
            ["Evidence ID", ev.evidence_id],
            ["Case Reference", ev.case_ref],
            ["Title / Type", f"{ev.title} ({ev.evidence_type.value})"],
            ["Status", ev.status.value],
            ["Location / Collected", f"{ev.collection_location} @ {ev.collected_at.isoformat()}"],
            [
                "Current Custodian",
                f"{ev.current_custodian.full_name} ({ev.current_custodian.role.value})",
            ],
            ["Original File", f"{ev.original_filename} ({ev.file_size_bytes} bytes)"],
            ["Plaintext SHA-256", ev.plaintext_sha256],
            ["Ciphertext SHA-256", ev.ciphertext_sha256],
            ["Registration Tx", f"{ev.tx_hash} (Block {ev.block_number})"],
        ]
        custody_rows = [
            [
                ce.event_timestamp.strftime("%Y-%m-%d %H:%M UTC"),
                ce.action,
                ce.from_user.username if ce.from_user else "-",
                ce.to_user.username if ce.to_user else "-",
                ce.tx_hash[:18] + "...",
                ce.note[:60],
            ]
            for ce in ev.custody_events
        ]
        verify_rows = [
            [
                vl.created_at.strftime("%Y-%m-%d %H:%M UTC"),
                vl.overall_result,
                vl.mode,
                f"CT:{vl.ciphertext_intact} / PT:{vl.plaintext_intact}",
                (vl.tx_hash or "-")[:18] + "...",
            ]
            for vl in verifications
        ]
        payload = _build_pdf_bytes(
            f"Chain of Custody & Integrity Report: {ev.evidence_id}",
            meta_rows,
            [
                (
                    "Chain of Custody Timeline",
                    ["Timestamp", "Action", "From", "To", "Tx Hash", "Note"],
                    custody_rows,
                ),
                (
                    "Verification History",
                    ["Timestamp", "Result", "Mode", "Checks", "Tx Hash"],
                    verify_rows,
                ),
            ],
        )
        mime = "application/pdf"
        filename = f"{ev.evidence_id}_report.pdf"

    db.add(
        Report(
            report_type="evidence",
            evidence_id=ev.evidence_id,
            format=fmt,
            generated_by_id=user.id,
            file_sha256=sha256_bytes(payload),
        )
    )
    record_access_log(
        db,
        action="REPORT_EXPORT",
        user_id=user.id,
        evidence_id=ev.evidence_id,
        details={"report_type": "evidence", "format": fmt},
    )
    db.commit()
    return send_file(io.BytesIO(payload), mimetype=mime, as_attachment=True, download_name=filename)


@reports_bp.get("/access-log")
@roles_required(UserRole.ADMIN, UserRole.INVESTIGATOR)
def export_access_log_report():
    """Export audit/access log report as CSV or PDF."""
    user = get_current_user()
    db = get_db()
    fmt = _parse_format("csv")

    stmt = select(AccessLog)
    if user.role == UserRole.INVESTIGATOR:
        assigned_ids = select(Evidence.evidence_id).where(
            (Evidence.registered_by_id == user.id) | (Evidence.current_custodian_id == user.id)
        )
        stmt = stmt.where(AccessLog.evidence_id.in_(assigned_ids))
    logs = db.scalars(stmt.order_by(AccessLog.created_at.desc()).limit(500)).all()

    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            ["Timestamp (UTC)", "User", "Role", "Action", "Evidence ID", "Status", "IP", "Details"]
        )
        for row in logs:
            writer.writerow(
                [
                    row.created_at.isoformat(),
                    row.user.username if row.user else "anonymous",
                    row.user.role.value if row.user else "-",
                    row.action,
                    row.evidence_id or "-",
                    row.status_code,
                    row.ip_address,
                    row.details,
                ]
            )
        payload = out.getvalue().encode("utf-8")
        mime = "text/csv"
        filename = "access_audit_log.csv"
    else:
        rows = [
            [
                row.created_at.strftime("%Y-%m-%d %H:%M"),
                row.user.username if row.user else "anon",
                row.action,
                row.evidence_id or "-",
                str(row.status_code),
                row.details[:50],
            ]
            for row in logs
        ]
        payload = _build_pdf_bytes(
            "System Access & Audit Log Report",
            [
                ["Generated By", f"{user.full_name} ({user.role.value})"],
                ["Total Rows", str(len(logs))],
            ],
            [
                (
                    "Audit Events",
                    ["Timestamp", "User", "Action", "Evidence ID", "HTTP", "Details"],
                    rows,
                )
            ],
        )
        mime = "application/pdf"
        filename = "access_audit_log.pdf"

    db.add(
        Report(
            report_type="access_log",
            evidence_id=None,
            format=fmt,
            generated_by_id=user.id,
            file_sha256=sha256_bytes(payload),
        )
    )
    record_access_log(
        db,
        action="REPORT_EXPORT",
        user_id=user.id,
        details={"report_type": "access_log", "format": fmt},
    )
    db.commit()
    return send_file(io.BytesIO(payload), mimetype=mime, as_attachment=True, download_name=filename)


@reports_bp.get("/verification/<evidence_id>")
@jwt_required()
def export_verification_report(evidence_id: str):
    """Export verification history report for an evidence item as PDF or CSV."""
    user = get_current_user()
    db = get_db()
    fmt = _parse_format("pdf")
    ev = _get_visible_evidence(db, user, evidence_id)
    logs = db.scalars(
        select(VerificationLog)
        .where(VerificationLog.evidence_id == ev.evidence_id)
        .order_by(VerificationLog.created_at.desc())
    ).all()

    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            [
                "Timestamp",
                "Evidence ID",
                "Result",
                "Mode",
                "Ciphertext Intact",
                "Plaintext Intact",
                "Expected SHA-256",
                "Computed SHA-256",
                "Tx Hash",
                "Failure Reason",
            ]
        )
        for vl in logs:
            writer.writerow(
                [
                    vl.created_at.isoformat(),
                    vl.evidence_id,
                    vl.overall_result,
                    vl.mode,
                    vl.ciphertext_intact,
                    vl.plaintext_intact,
                    vl.expected_sha256,
                    vl.computed_sha256,
                    vl.tx_hash or "",
                    vl.failure_reason,
                ]
            )
        payload = out.getvalue().encode("utf-8")
        mime = "text/csv"
        filename = f"{ev.evidence_id}_verification.csv"
    else:
        meta = [
            ["Evidence ID", ev.evidence_id],
            ["On-Chain Plaintext SHA-256", ev.plaintext_sha256],
            ["Stored Ciphertext SHA-256", ev.ciphertext_sha256],
            ["Current Status", ev.status.value],
        ]
        rows = [
            [
                vl.created_at.strftime("%Y-%m-%d %H:%M"),
                vl.overall_result,
                vl.verified_by.username,
                f"CT:{vl.ciphertext_intact} / PT:{vl.plaintext_intact}",
                vl.computed_sha256[:16] + "...",
                (vl.tx_hash or "-")[:16] + "...",
            ]
            for vl in logs
        ]
        payload = _build_pdf_bytes(
            f"Integrity Verification Report: {ev.evidence_id}",
            meta,
            [
                (
                    "Verification Runs",
                    ["Timestamp", "Result", "Verifier", "Checks", "Computed Hash", "Tx Hash"],
                    rows,
                )
            ],
        )
        mime = "application/pdf"
        filename = f"{ev.evidence_id}_verification.pdf"

    db.add(
        Report(
            report_type="verification",
            evidence_id=ev.evidence_id,
            format=fmt,
            generated_by_id=user.id,
            file_sha256=sha256_bytes(payload),
        )
    )
    record_access_log(
        db,
        action="REPORT_EXPORT",
        user_id=user.id,
        evidence_id=ev.evidence_id,
        details={"report_type": "verification", "format": fmt},
    )
    db.commit()
    return send_file(io.BytesIO(payload), mimetype=mime, as_attachment=True, download_name=filename)


@reports_bp.get("/history")
@jwt_required()
def list_generated_reports():
    """List recently generated report audit records."""
    user = get_current_user()
    db = get_db()
    stmt = select(Report)
    if user.role != UserRole.ADMIN:
        stmt = stmt.where(Report.generated_by_id == user.id)
    rows = db.scalars(stmt.order_by(Report.created_at.desc()).limit(50)).all()
    return (
        jsonify(
            {
                "reports": [
                    {
                        "id": r.id,
                        "report_type": r.report_type,
                        "evidence_id": r.evidence_id,
                        "format": r.format,
                        "file_sha256": r.file_sha256,
                        "generated_by": r.generated_by.username if r.generated_by else None,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in rows
                ]
            }
        ),
        200,
    )
