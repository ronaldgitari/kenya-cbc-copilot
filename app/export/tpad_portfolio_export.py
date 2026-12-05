"""One-click PDF/Word evidence-portfolio export for Module 3 (TPAD Readiness
& Portfolio Coach).

WHY A FILE EXPORT, NOT A LIVE INTEGRATION: the user confirmed (2026-12-04)
that TSC's TPAD portal (tpad2.tsc.go.ke) has no public API and they have no
credentials to probe it further -- so this module's whole job is to hand a
teacher a document they print, save, or manually upload to that portal
themselves, matching the paper tool's own layout (NEW-TPAD-TOOL.pdf) closely
enough to be directly useful for that, plus the evidence/coaching notes the
paper form has no room for.

Both formats are built from the SAME gathered data (_gather_portfolio_data)
so the PDF and DOCX outputs can never drift from each other -- one function
assembles the content, two renderers lay it out.

Reuses app/retrieval/tpad_retriever.py and app/authoring/tpad_coach.py's
pure rule-based gap-flagging (NOT the model-calling micro-coaching -- an
export shouldn't require a live model-gateway call or incur its cost/latency
just to produce a document the teacher already has the underlying ratings
for; the flagged gaps/trends are cheap, deterministic summaries of data
already in hand).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.authoring.tpad_coach import detect_declining_trend, flag_gaps
from app.retrieval.tpad_retriever import (
    get_evidence_notes,
    get_learner_progress,
    get_ratings,
    get_standards_with_indicators,
)

_TERM_ORDER = ["T1", "T2", "T3"]
_RATING_KINDS = ["appraisee_rating", "appraiser_rating", "agreed_rating"]


def _gather_portfolio_data(cur, appraisal_period_id: str) -> dict:
    """Pulls everything an export needs into one plain dict, independent of
    output format."""
    cur.execute(
        """
        SELECT p.teacher_id, p.tsc_no, p.designation, p.institution, p.zone, p.sub_county, p.county,
               p.period_start, p.period_end, u.full_name
        FROM tpad_appraisal_periods p
        JOIN users u ON u.id = p.teacher_id
        WHERE p.id = %s
        """,
        (appraisal_period_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"No tpad_appraisal_periods row found for id {appraisal_period_id!r}")
    (teacher_id, tsc_no, designation, institution, zone, sub_county, county,
     period_start, period_end, full_name) = row

    header = {
        "full_name": full_name, "tsc_no": tsc_no, "designation": designation, "institution": institution,
        "zone": zone, "sub_county": sub_county, "county": county,
        "period_start": period_start, "period_end": period_end,
    }

    standards = get_standards_with_indicators(cur)
    ratings = get_ratings(cur, appraisal_period_id, term=None)
    all_notes = {}
    for note in get_evidence_notes(cur, appraisal_period_id):
        all_notes.setdefault(note["indicator_id"], []).append(note)

    standards_out = []
    for standard in standards:
        indicators_out = []
        for indicator in standard.indicators:
            by_term = {}
            for term in _TERM_ORDER:
                row = ratings.get((indicator.id, term), {})
                by_term[term] = {k: row.get(k) for k in _RATING_KINDS}
            indicators_out.append({
                "ordinal": indicator.ordinal, "description": indicator.description,
                "weight": indicator.weight, "is_duplicate": indicator.duplicate_of_id is not None,
                "ratings_by_term": by_term,
                "evidence_notes": [n["note_text"] for n in all_notes.get(indicator.id, [])],
            })
        standards_out.append({
            "standard_number": standard.standard_number, "title": standard.title,
            "indicator_weight": standard.indicator_weight, "max_score": standard.max_score,
            "indicators": indicators_out,
        })

    learner_progress = get_learner_progress(cur, appraisal_period_id)

    # Cheap, deterministic readiness summary -- no model call (see module
    # docstring). One pass per recorded term that has at least one rating.
    readiness_summary = {}
    for term in _TERM_ORDER:
        if not any(ratings.get((ind.id, term), {}).get("appraisee_rating") is not None
                   for s in standards for ind in s.indicators):
            continue
        gaps = flag_gaps(cur, appraisal_period_id, term)
        readiness_summary[term] = {
            "low_count": sum(1 for g in gaps if g.severity == "low"),
            "watch_count": sum(1 for g in gaps if g.severity == "watch"),
            "gaps": gaps,
        }
    trends = detect_declining_trend(cur, appraisal_period_id)

    return {
        "header": header, "standards": standards_out, "learner_progress": learner_progress,
        "readiness_summary": readiness_summary, "trends": trends,
    }


def _rating_cell(ratings_by_term: dict, term: str) -> str:
    row = ratings_by_term[term]
    parts = []
    for label, key in (("Self", "appraisee_rating"), ("Appr.", "appraiser_rating"), ("Agr.", "agreed_rating")):
        val = row[key]
        parts.append(f"{label}: {val if val is not None else '-'}")
    return "\n".join(parts)


def export_portfolio_pdf(cur, appraisal_period_id: str, output_path: str) -> str:
    """Writes a PDF to output_path. Returns output_path for convenience."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    data = _gather_portfolio_data(cur, appraisal_period_id)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("Teacher Performance Appraisal and Development (TPAD)", styles["Title"]))
    story.append(Paragraph("Evidence Portfolio -- prepared for review ahead of formal TSC appraisal/upload",
                            styles["Normal"]))
    story.append(Spacer(1, 0.4 * cm))

    h = data["header"]
    header_rows = [
        ["Name", h["full_name"] or "", "TSC No.", h["tsc_no"] or ""],
        ["Designation", h["designation"] or "", "Institution", h["institution"] or ""],
        ["Zone", h["zone"] or "", "Sub County", h["sub_county"] or ""],
        ["County", h["county"] or "", "Period",
         f"{h['period_start'] or '?'} to {h['period_end'] or '?'}"],
    ]
    header_table = Table(header_rows, colWidths=[3 * cm, 6 * cm, 3 * cm, 6 * cm])
    header_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.6 * cm))

    story.append(Paragraph("3.1 TPAD Teaching Standards", styles["Heading2"]))
    story.append(Paragraph(
        "Note: subtotal/aggregate/annual scores are not computed here -- the source TPAD tool does not state "
        "the formula converting a 1-5 rating into a score against an indicator's printed weight. See the raw "
        "ratings below.", styles["Italic"],
    ))
    for standard in data["standards"]:
        max_score_str = str(standard["max_score"]) if standard["max_score"] is not None else "not given in source"
        story.append(Paragraph(
            f"{standard['standard_number']} {standard['title']} "
            f"(Wt-{standard['indicator_weight']:g} per indicator, Max {max_score_str})",
            styles["Heading3"],
        ))
        rows = [["#", "Indicator", "T1", "T2", "T3"]]
        for ind in standard["indicators"]:
            desc = ind["description"] + ("  [duplicate in source]" if ind["is_duplicate"] else "")
            rows.append([
                ind["ordinal"], Paragraph(desc, styles["BodyText"]),
                _rating_cell(ind["ratings_by_term"], "T1"),
                _rating_cell(ind["ratings_by_term"], "T2"),
                _rating_cell(ind["ratings_by_term"], "T3"),
            ])
        table = Table(rows, colWidths=[1 * cm, 9 * cm, 2.3 * cm, 2.3 * cm, 2.3 * cm], repeatRows=1)
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(table)
        story.append(Spacer(1, 0.3 * cm))

        for ind in standard["indicators"]:
            if ind["evidence_notes"]:
                note_text = "; ".join(ind["evidence_notes"])
                story.append(Paragraph(
                    f"<b>Evidence ({ind['ordinal']}):</b> {note_text}", styles["BodyText"],
                ))
        story.append(Spacer(1, 0.4 * cm))

    if data["learner_progress"]:
        story.append(Paragraph("Annual Learners Progress", styles["Heading2"]))
        rows = [["Term", "Subject", "Class/Form", "Prev. Yr Mean", "Target Mean", "Current Term Mean", "Deviation"]]
        for lp in data["learner_progress"]:
            rows.append([lp["term"], lp["subject"], lp["class_form"], lp["previous_year_mean"],
                         lp["target_mean_score"], lp["current_term_mean"], lp["deviation"]])
        lp_table = Table(rows, repeatRows=1)
        lp_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
        ]))
        story.append(lp_table)
        story.append(Spacer(1, 0.4 * cm))

    if data["readiness_summary"] or data["trends"]:
        story.append(Paragraph("Readiness Summary (self-assessment only, not an official TSC score)",
                                styles["Heading2"]))
        for term, summary in data["readiness_summary"].items():
            story.append(Paragraph(
                f"{term}: {summary['low_count']} indicator(s) needing attention, "
                f"{summary['watch_count']} to keep an eye on.", styles["Normal"],
            ))
            for g in summary["gaps"]:
                story.append(Paragraph(
                    f"  - [{g.severity.upper()}] {g.standard_title} ({g.ordinal}): self-rated {g.appraisee_rating}/5",
                    styles["BodyText"],
                ))
        for t in data["trends"]:
            story.append(Paragraph(
                f"Declining trend: {t.standard_title} ({t.ordinal}) -- {t.ratings_by_term}, dropped {t.drop} point(s).",
                styles["BodyText"],
            ))

    doc = SimpleDocTemplate(output_path, pagesize=A4, topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    doc.build(story)
    return output_path


def export_portfolio_docx(cur, appraisal_period_id: str, output_path: str) -> str:
    """Writes a .docx to output_path. Returns output_path for convenience."""
    from docx import Document
    from docx.shared import Pt

    data = _gather_portfolio_data(cur, appraisal_period_id)
    doc = Document()

    doc.add_heading("Teacher Performance Appraisal and Development (TPAD)", level=0)
    doc.add_paragraph("Evidence Portfolio -- prepared for review ahead of formal TSC appraisal/upload")

    h = data["header"]
    header_table = doc.add_table(rows=4, cols=4)
    header_table.style = "Light Grid Accent 1"
    header_cells = [
        ("Name", h["full_name"] or "", "TSC No.", h["tsc_no"] or ""),
        ("Designation", h["designation"] or "", "Institution", h["institution"] or ""),
        ("Zone", h["zone"] or "", "Sub County", h["sub_county"] or ""),
        ("County", h["county"] or "", "Period", f"{h['period_start'] or '?'} to {h['period_end'] or '?'}"),
    ]
    for r, (k1, v1, k2, v2) in enumerate(header_cells):
        header_table.cell(r, 0).text = k1
        header_table.cell(r, 1).text = str(v1)
        header_table.cell(r, 2).text = k2
        header_table.cell(r, 3).text = str(v2)

    doc.add_heading("3.1 TPAD Teaching Standards", level=1)
    note = doc.add_paragraph(
        "Note: subtotal/aggregate/annual scores are not computed here -- the source TPAD tool does not state "
        "the formula converting a 1-5 rating into a score against an indicator's printed weight. See the raw "
        "ratings below."
    )
    note.runs[0].italic = True

    for standard in data["standards"]:
        max_score_str = str(standard["max_score"]) if standard["max_score"] is not None else "not given in source"
        doc.add_heading(
            f"{standard['standard_number']} {standard['title']} "
            f"(Wt-{standard['indicator_weight']:g} per indicator, Max {max_score_str})",
            level=2,
        )
        table = doc.add_table(rows=1, cols=5)
        table.style = "Light Grid Accent 1"
        hdr = table.rows[0].cells
        for i, label in enumerate(["#", "Indicator", "T1", "T2", "T3"]):
            hdr[i].text = label
        for ind in standard["indicators"]:
            row_cells = table.add_row().cells
            desc = ind["description"] + ("  [duplicate in source]" if ind["is_duplicate"] else "")
            row_cells[0].text = ind["ordinal"]
            row_cells[1].text = desc
            row_cells[2].text = _rating_cell(ind["ratings_by_term"], "T1")
            row_cells[3].text = _rating_cell(ind["ratings_by_term"], "T2")
            row_cells[4].text = _rating_cell(ind["ratings_by_term"], "T3")

        for ind in standard["indicators"]:
            if ind["evidence_notes"]:
                p = doc.add_paragraph()
                run = p.add_run(f"Evidence ({ind['ordinal']}): ")
                run.bold = True
                p.add_run("; ".join(ind["evidence_notes"]))

    if data["learner_progress"]:
        doc.add_heading("Annual Learners Progress", level=1)
        table = doc.add_table(rows=1, cols=7)
        table.style = "Light Grid Accent 1"
        hdr = table.rows[0].cells
        for i, label in enumerate(["Term", "Subject", "Class/Form", "Prev. Yr Mean", "Target Mean",
                                    "Current Term Mean", "Deviation"]):
            hdr[i].text = label
        for lp in data["learner_progress"]:
            row_cells = table.add_row().cells
            for i, val in enumerate([lp["term"], lp["subject"], lp["class_form"], lp["previous_year_mean"],
                                      lp["target_mean_score"], lp["current_term_mean"], lp["deviation"]]):
                row_cells[i].text = "" if val is None else str(val)

    if data["readiness_summary"] or data["trends"]:
        doc.add_heading("Readiness Summary (self-assessment only, not an official TSC score)", level=1)
        for term, summary in data["readiness_summary"].items():
            doc.add_paragraph(
                f"{term}: {summary['low_count']} indicator(s) needing attention, "
                f"{summary['watch_count']} to keep an eye on."
            )
            for g in summary["gaps"]:
                doc.add_paragraph(
                    f"[{g.severity.upper()}] {g.standard_title} ({g.ordinal}): self-rated {g.appraisee_rating}/5",
                    style="List Bullet",
                )
        for t in data["trends"]:
            doc.add_paragraph(
                f"Declining trend: {t.standard_title} ({t.ordinal}) -- {t.ratings_by_term}, dropped {t.drop} point(s).",
                style="List Bullet",
            )

    for style_name in ("Normal",):
        doc.styles[style_name].font.size = Pt(10)

    doc.save(output_path)
    return output_path


if __name__ == "__main__":
    import argparse

    import psycopg

    from app.config import load_config

    parser = argparse.ArgumentParser(description="Export a teacher's TPAD evidence portfolio (PDF and/or DOCX).")
    parser.add_argument("appraisal_period_id")
    parser.add_argument("--out", default="tpad_portfolio", help="Output path WITHOUT extension")
    parser.add_argument("--format", choices=["pdf", "docx", "both"], default="both")
    args = parser.parse_args()

    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            if args.format in ("pdf", "both"):
                path = export_portfolio_pdf(cur, args.appraisal_period_id, f"{args.out}.pdf")
                print(f"Wrote {path}")
            if args.format in ("docx", "both"):
                path = export_portfolio_docx(cur, args.appraisal_period_id, f"{args.out}.docx")
                print(f"Wrote {path}")
