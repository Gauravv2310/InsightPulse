"""CSV and PDF exports with source and model provenance."""

import csv
import io
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from uuid import UUID

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analysis import AspectResult, SentimentResult
from app.models.dataset import Dataset, Review
from app.models.user import Workspace
from app.services.analytics import get_aspect_summary, get_overview

INDIGO = colors.HexColor("#5863c8")
PALE = colors.HexColor("#f1f2ff")
TEXT = colors.HexColor("#263248")
MUTED = colors.HexColor("#718096")
GRID = colors.HexColor("#e4e9f0")


def _source_rows(db: Session, workspace_id: UUID, dataset_id: UUID | None):
    query = (
        select(Review, Dataset.name, SentimentResult)
        .join(Dataset, Review.dataset_id == Dataset.id)
        .join(Workspace, Dataset.workspace_id == Workspace.id)
        .outerjoin(SentimentResult, SentimentResult.review_id == Review.id)
        .where(Workspace.id == workspace_id)
        .order_by(Review.review_date.desc().nullslast(), Review.id)
    )
    if dataset_id:
        query = query.where(Dataset.id == dataset_id)
    return db.execute(query).all()


def _aspect_map(db: Session, review_ids: list[UUID]) -> dict[UUID, list[AspectResult]]:
    result: dict[UUID, list[AspectResult]] = {review_id: [] for review_id in review_ids}
    if review_ids:
        for aspect in db.scalars(
            select(AspectResult)
            .where(AspectResult.review_id.in_(review_ids))
            .order_by(AspectResult.aspect_name)
        ):
            result[aspect.review_id].append(aspect)
    return result


def _csv_safe(value):
    if value is None:
        return ""
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def create_reviews_csv(db: Session, workspace_id: UUID, dataset_id: UUID | None) -> bytes:
    rows = _source_rows(db, workspace_id, dataset_id)
    aspects = _aspect_map(db, [review.id for review, _, _ in rows])
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "review_id", "dataset_name", "review_date", "rating", "product", "language",
        "review_text", "sentiment", "confidence", "model_name", "model_version",
        "aspects", "aspect_evidence",
    ])
    for review, dataset_name, result in rows:
        review_aspects = aspects[review.id]
        writer.writerow([
            str(review.id), _csv_safe(dataset_name), review.review_date.isoformat() if review.review_date else "",
            review.rating if review.rating is not None else "", _csv_safe(review.product_identifier),
            _csv_safe(review.language), _csv_safe(review.original_text),
            result.overall_sentiment if result else "unanalyzed",
            result.confidence if result and result.confidence is not None else "",
            result.model_name if result else "", result.model_version if result and result.model_version else "",
            _csv_safe("; ".join(f"{item.aspect_name}:{item.sentiment}" for item in review_aspects)),
            _csv_safe(" | ".join(item.evidence_text or "" for item in review_aspects)),
        ])
    return output.getvalue().encode("utf-8-sig")


def _register_fonts() -> tuple[str, str]:
    regular, bold = "Helvetica", "Helvetica-Bold"
    font_dir = Path(reportlab.__file__).parent / "fonts"
    regular_path, bold_path = font_dir / "Vera.ttf", font_dir / "VeraBd.ttf"
    if regular_path.exists() and bold_path.exists():
        if "InsightPulseVera" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("InsightPulseVera", str(regular_path)))
            pdfmetrics.registerFont(TTFont("InsightPulseVera-Bold", str(bold_path)))
        regular, bold = "InsightPulseVera", "InsightPulseVera-Bold"
    return regular, bold


def _clean_pdf_text(value: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", value)


def create_reviews_pdf(
    db: Session, workspace_id: UUID, workspace_name: str, dataset_id: UUID | None
) -> bytes:
    rows = _source_rows(db, workspace_id, dataset_id)
    model_names = sorted({result.model_name for _, _, result in rows if result and result.model_name})
    model_summary = ", ".join(model_names) if model_names else "no analyzed reviews"
    overview = get_overview(db, workspace_id, dataset_id)
    aspect_summary = get_aspect_summary(db, workspace_id, dataset_id)
    aspects = _aspect_map(db, [review.id for review, _, _ in rows])
    selected_dataset_name = db.scalar(
        select(Dataset.name).where(Dataset.id == dataset_id)
    ) if dataset_id else None
    regular, bold = _register_fonts()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="IPTitle", parent=styles["Title"], fontName=bold, fontSize=23,
        leading=28, textColor=TEXT, alignment=TA_LEFT, spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="IPBody", parent=styles["BodyText"], fontName=regular, fontSize=8.5,
        leading=12, textColor=TEXT, spaceAfter=3,
    ))
    styles.add(ParagraphStyle(
        name="IPSmall", parent=styles["BodyText"], fontName=regular, fontSize=7.2,
        leading=9, textColor=MUTED,
    ))
    styles.add(ParagraphStyle(
        name="IPSection", parent=styles["Heading2"], fontName=bold, fontSize=12,
        leading=15, textColor=INDIGO, spaceBefore=12, spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="IPQuote", parent=styles["BodyText"], fontName=regular, fontSize=8,
        leading=11, textColor=TEXT,
    ))
    buffer = io.BytesIO()

    def draw_footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(GRID)
        canvas.line(0.65 * inch, 0.55 * inch, 7.85 * inch, 0.55 * inch)
        canvas.setFont(regular, 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(0.65 * inch, 0.36 * inch, "InsightPulse | Customer feedback report | Source data from this workspace")
        canvas.drawRightString(7.85 * inch, 0.36 * inch, f"Page {document.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer, pagesize=letter, rightMargin=0.65 * inch, leftMargin=0.65 * inch,
        topMargin=0.6 * inch, bottomMargin=0.78 * inch,
        title="InsightPulse customer feedback report", author="InsightPulse",
    )
    story = [
        Paragraph("INSIGHTPULSE / FEEDBACK INTELLIGENCE", styles["IPSmall"]),
        Spacer(1, 10),
        Paragraph("Customer feedback report", styles["IPTitle"]),
        Paragraph(escape(workspace_name), styles["IPBody"]),
        *([Paragraph("Dataset: " + escape(selected_dataset_name), styles["IPBody"])] if selected_dataset_name else []),
        Paragraph(
            "Generated " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            + (" | Dataset-scoped report" if dataset_id else " | All workspace datasets"),
            styles["IPSmall"],
        ),
        Spacer(1, 9), HRFlowable(width="100%", thickness=1.2, color=GRID),
        Paragraph("At a glance", styles["IPSection"]),
    ]
    summary_data = [
        ["Reviews", "Analyzed", "Unanalyzed", "Avg. rating"],
        [str(overview.total_reviews), str(overview.analyzed_reviews), str(overview.unanalyzed_reviews),
         f"{overview.average_rating:.2f} / 5" if overview.average_rating is not None else "Not available"],
    ]
    summary_table = Table(summary_data, colWidths=[1.7 * inch] * 4, hAlign="LEFT")
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PALE), ("TEXTCOLOR", (0, 0), (-1, 0), INDIGO),
        ("FONTNAME", (0, 0), (-1, 0), bold), ("FONTNAME", (0, 1), (-1, 1), bold),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("TEXTCOLOR", (0, 1), (-1, 1), TEXT),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID), ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(summary_table)
    story.append(Paragraph("Sentiment distribution", styles["IPSection"]))
    sentiment_rows = [["Sentiment", "Reviews", "Share of analyzed"]]
    sentiment_rows.extend(
        [item.sentiment.title(), str(item.count), f"{item.percentage:.2f}%"]
        for item in overview.sentiments
    )
    sentiment_table = Table(sentiment_rows, colWidths=[2.1 * inch, 1.2 * inch, 1.8 * inch], repeatRows=1)
    sentiment_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PALE), ("TEXTCOLOR", (0, 0), (-1, 0), INDIGO),
        ("FONTNAME", (0, 0), (-1, 0), bold), ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(sentiment_table)
    story.append(Paragraph("Aspect mentions", styles["IPSection"]))
    if aspect_summary:
        aspect_rows = [["Aspect", "Mentions", "Positive", "Negative", "Neutral"]]
        for aspect in aspect_summary[:12]:
            counts = {item.sentiment: item.count for item in aspect.sentiments}
            aspect_rows.append([
                aspect.aspect_name.title(), str(aspect.mention_count),
                str(counts.get("positive", 0)), str(counts.get("negative", 0)),
                str(counts.get("neutral", 0)),
            ])
        aspect_table = Table(aspect_rows, colWidths=[2 * inch, 1.1 * inch, 1 * inch, 1 * inch, 1 * inch], repeatRows=1)
        aspect_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PALE), ("TEXTCOLOR", (0, 0), (-1, 0), INDIGO),
            ("FONTNAME", (0, 0), (-1, 0), bold), ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.4, GRID), ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(aspect_table)
    else:
        story.append(Paragraph("No aspect predictions are available for this scope.", styles["IPBody"]))

    story.append(Paragraph("Review evidence", styles["IPSection"]))
    story.append(Paragraph(
        "Examples below are source reviews, not assistant-generated quotes. Review IDs make each item traceable.",
        styles["IPSmall"],
    ))
    for review, dataset_name, result in rows[:30]:
        sentiment = result.overall_sentiment.title() if result else "Unanalyzed"
        metadata = f"{dataset_name} | {review.review_date.isoformat() if review.review_date else 'No date'} | {sentiment} | Review {review.id}"
        aspect_text = ", ".join(
            f"{item.aspect_name}: {item.sentiment}" for item in aspects[review.id]
        )
        story.extend([
            Spacer(1, 8),
            Paragraph(escape(_clean_pdf_text(metadata)), styles["IPSmall"]),
            Paragraph("“" + escape(_clean_pdf_text(review.original_text[:650])) + "”", styles["IPQuote"]),
        ])
        if aspect_text:
            story.append(Paragraph("Aspects: " + escape(aspect_text), styles["IPSmall"]))
    if not rows:
        story.append(Paragraph("No review records were found in this scope.", styles["IPBody"]))

    story.extend([
        Spacer(1, 12), HRFlowable(width="100%", thickness=0.6, color=GRID),
        Paragraph("Method and provenance", styles["IPSection"]),
        Paragraph(
            f"Counts and ratings are deterministic database aggregates. Recorded sentiment models: {escape(model_summary)}. "
            "Transformer scores are model outputs, not calibrated probabilities; Spanish uses a lexicon heuristic. "
            "Aspect labels use separate lightweight lexicon rules. "
            "The separate evaluation smoke-check examples are never exported. Synthetic demo reviews may appear if "
            "they are part of the selected workspace or dataset. The review evidence section is limited to the "
            "first 30 records in the selected scope.",
            styles["IPSmall"],
        ),
    ])
    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return buffer.getvalue()
